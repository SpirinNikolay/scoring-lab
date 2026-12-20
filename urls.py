from threading import Lock

from django.contrib import admin
from django.contrib.auth.views import LoginView,LogoutView
from django.contrib.auth.decorators import login_required
from django.shortcuts import render,redirect
from django.urls import path
from django import forms
from django.utils.timezone import localtime
from tinydb import TinyDB
from settings import DATA


import csv, io, hashlib, json, math
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from catalog.models import Sample

fields=['income','amount','load','late','default']
labels=['Доход, ₽','Займ, ₽','Нагрузка (0–1)','Просрочки','Дефолт (0/1)']

def parse(row):
    if len(row)!=5:
        raise ValueError
    a,b,c,d,e=map(float,row)
    if not (0<a<=1e9 and 0<b<=1e9 and 0<=c<=1 and 0<=d<=10000 and d.is_integer() and e in (0,1)):
        raise ValueError
    return [a,b,c,int(d),int(e)]

def save(request,rows,title,action,parent=None):
    raw=json.dumps(rows,separators=(',',':')).encode()
    digest=hashlib.sha256(raw).hexdigest()
    existing=Sample.objects.filter(digest=digest).only('id').first()
    if existing:
        messages.info(request,'Такой набор уже есть. Открыта существующая версия.')
        return redirect('table',existing.pk)
    sample=Sample.objects.create(size=len(raw),category=parent.category if parent else ('imported' if action=='Импорт CSV' else 'generated'),title=title,records=rows,digest=digest,author=request.user.username,action=action,parent=parent)
    log(request.user,f'{action} · набор {sample.pk}')
    return redirect('table',sample.pk)

@login_required
def catalog(request):
    if request.method=='POST':
        try:
            if 'seed' in request.POST:
                from experiment import simulate
                seed=int(request.POST['seed'])
                if not 0<=seed<=999999:
                    raise ValueError
                x,y=simulate(seed)
                return save(request,[parse([*r,v]) for r,v in zip(x,y)],f'Выборка {seed}','Генерация')
            f=request.FILES.get('csv')
            if not f or f.size>5000000:
                raise ValueError
            reader=csv.reader(io.StringIO(f.read().decode('utf-8-sig')),strict=True)
            if next(reader,None)!=fields:
                raise ValueError
            rows=[]
            for line,r in enumerate(reader,2):
                if line>50001:
                    raise ValueError
                rows.append(parse(r))
            if not rows:
                raise ValueError
            return save(request,rows,f.name[:100],'Импорт CSV')
        except (ValueError,csv.Error,OverflowError):
            messages.error(request,'Проверьте формат и диапазоны значений. Строка или заголовок: '+str(locals().get('line',1)))
    return render(request,'catalog.html',dict(samples=Sample.objects.filter(archived=False).defer('records').order_by('-pk')))

@login_required
def table(request,pk):
    s=get_object_or_404(Sample,pk=pk)
    if s.archived:
        messages.info(request,'Набор в архиве. Администратор может его активировать.')
        return redirect('/storage/')
    Sample.objects.filter(pk=pk).update(accessed=now())
    rows=s.records
    if request.method=='POST':
        try:
            i=int(request.POST.get('row',0))
            if not 0<=i<=len(rows):
                raise ValueError
            if 'remove' in request.POST and i and len(rows)>1:
                rows.pop(i-1)
                action=f'Удалена строка {i}'
            else:
                r=parse([request.POST.get(k,'') for k in fields])
                if i:
                    rows[i-1]=r
                else:
                    rows.append(r)
                action=f'Изменена строка {i}' if i else 'Добавлена заявка'
            return save(request,rows,s.title,action,s)
        except (ValueError,OverflowError):
            messages.error(request,'Проверьте значения полей. Последнюю заявку удалять нельзя.')
    q=request.GET.get('q','').strip()
    outcome=request.GET.get('out','')
    sort=request.GET.get('sort','0')
    order=int(sort) if sort in ['0','1','2','3','4','5'] else 0
    data=[(i,*r) for i,r in enumerate(rows,1) if (not q or q in str(i)) and (not outcome or str(r[-1])==outcome)]
    data.sort(key=lambda r:r[order],reverse=request.GET.get('desc')=='1')
    if 'download' in request.GET:
        response=HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition']='attachment; filename="sample-%s.csv"'%pk
        writer=csv.writer(response)
        writer.writerow(fields)
        writer.writerows(r[1:] for r in data)
        return response
    params=request.GET.copy()
    params.pop('page',None)
    repeated=len(rows)-len({tuple(r) for r in rows})
    return render(request,'table.html',dict(sample=s,repeated=repeated,page=Paginator(data,25).get_page(request.GET.get('page')),params=params.urlencode(),labels=labels,order=order))

lock=Lock()
class Trial(forms.Form):
    sample=forms.ModelChoiceField(queryset=Sample.objects.filter(archived=False).defer('records').order_by('-pk'),required=False,label='Набор',empty_label='Генерировать заново')
    seed=forms.IntegerField(label='Номер выборки / seed',min_value=0,max_value=999999,initial=42)
    threshold=forms.IntegerField(label='Порог отказа, %',min_value=1,max_value=99,initial=35)
    depth=forms.IntegerField(label='Глубина дерева',min_value=1,max_value=20,initial=5,required=False)
    trees=forms.IntegerField(label='Деревьев в лесу',min_value=1,max_value=200,initial=60,required=False)

@login_required
def home(request):
    form=Trial(request.POST if request.method=='POST' else None)
    if form.is_valid():
        sample,seed,t,depth,trees=form.cleaned_data.values()
        depth,trees=depth or 5,trees or 60
        records=sample.records if sample else None
        if records and min(sum(r[-1]==v for r in records) for v in (0,1))<5:
            form.add_error('sample','Для проверки нужно хотя бы 5 заявок каждого класса.')
        else:
            if sample: Sample.objects.filter(pk=sample.pk).update(accessed=now())
            from experiment import benchmark
            rows=benchmark(seed,t/100,records,depth,trees)
            with lock,TinyDB(DATA/'runs.json',storage=History) as db:
                i=db.insert(dict(seed=seed,t=t,rows=rows,user=request.user.username,date=localtime().strftime('%d.%m.%Y %H:%M'),sample=sample.pk if sample else None,n=len(records) if records else 10000,depth=depth,trees=trees))
            log(request.user,f'Запуск № {i} · порог {t}% · seed {seed}')
            return redirect('/?id='+str(i))
    with lock,TinyDB(DATA/'runs.json',storage=History) as db:
        history=list(reversed(db.all()))
    def find(k):
        return next((r for r in history if str(r.doc_id)==request.GET.get(k)),None)
    chosen=find('id') or (history[0] if history else None)
    other=find('compare')
    if not form.is_bound:
        r=chosen or {}
        form=Trial(initial=dict(seed=r.get('seed',42),threshold=r.get('t',35),depth=r.get('depth',5),trees=r.get('trees',60),sample=request.GET.get('sample',r.get('sample'))))
    if chosen:
        for row in chosen['rows']:
            if other:
                prev=next(x for x in other['rows'] if x['name']==row['name'])
                row['delta']=format(row['score']-prev['score'],'+.2f')
            row['advice']='Проверьте более низкий порог, чтобы сократить ошибочные выдачи.' if row['approve']>row['reject'] else 'Проверьте более высокий порог, чтобы сократить ошибочные отказы.'
            if row.get('scenarios'):
                best=min(row['scenarios'],key=lambda x:x[3])
                change=round(row['score']-best[3],2)
                if change>0:
                    row['advice']=f'На этой выборке порог {best[0]}% снижает индекс на {change:.2f} п. Ложные отказы {best[1]}%, ошибочные выдачи {best[2]}%. Проверьте эффект на независимой выборке.'
                else:
                    row['advice']='Соседние пороги не снизили индекс. Для проверки устойчивости повторите сравнение с другим seed.'
    trend=[(h.doc_id,h['rows'][0]['score'],round(100-h['rows'][0]['score'],2)) for h in history[:12]]
    return render(request,'lab.html',dict(form=form,run=chosen,history=history,other=other,trend=trend,eco=round(100-chosen["rows"][0]["score"],2) if chosen else None))

urlpatterns=[path('',home),path('login/',LoginView.as_view(template_name='lab.html')),path('logout/',LogoutView.as_view()),path('admin/',admin.site.urls)]


urlpatterns += [path('samples/',catalog),path('samples/<int:pk>/',table,name='table')]
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group,User
from django.utils.timezone import now
from control import Config,Policy,Event,log,archive,ProtectedError,InvalidToken,sqlite3,zlib,timedelta
from vault import History
import snapshots

def register(request):
    form=UserCreationForm(request.POST if request.method=='POST' else None)
    if form.is_valid():
        u=form.save()
        u.groups.add(Group.objects.get_or_create(name='Аудитор')[0])
        log(u,'Регистрация')
        return redirect('/login/')
    return render(request,'register.html',{'form':form})

@login_required
def storage(request):
    p=Policy.objects.get(pk=1)
    form=Config(instance=p)
    if request.method=='POST':
        op=request.POST.get('op')
        try:
            if op=='config':
                form=Config(request.POST,instance=p)
                if form.is_valid():
                    form.save()
                    log(request.user,'Изменены настройки '+', '.join(form.changed_data))
                    return redirect('/storage/')
                p.refresh_from_db()
            else:
                name=request.POST.get('name','')
                if op in ('full','increment'):
                    result='Создана копия '+snapshots.create(op=='increment')
                elif op=='verify':
                    snapshots.materialize(name)
                    result='Целостность цепочки подтверждена · '+name
                elif op=='restore':
                    result='Восстановлено и проверено · '+snapshots.restore(name)
                elif op in ('archive','activate','delete'):
                    s=Sample.objects.get(pk=int(name))
                    if op=='delete':
                        if not s.archived or request.POST.get('confirm')!='yes':
                            raise ValueError
                        s.delete()
                        result='Удалён архивный набор № '+name
                    else:
                        s.archived=op=='archive'
                        if not s.archived:
                            s.accessed=now()
                        s.save(update_fields=['archived','accessed','modified'])
                        result=('В архиве № ' if s.archived else 'Активирован № ')+name
                else:
                    raise ValueError
                log(request.user,result)
                messages.success(request,result)
                return redirect('/storage/')
        except ProtectedError:
            messages.error(request,'Сначала обработайте дочерние версии этого набора.')
        except (ValueError,InvalidToken,IndexError,KeyError,OSError,sqlite3.Error,zlib.error,Sample.DoesNotExist):
            messages.error(request,'Операция отменена. Проверьте копии, ключ, номер набора и подтверждение.')
            log(request.user,'Ошибка операции '+str(op))
    samples=list(Sample.objects.defer('records').order_by('-pk'))
    for s in samples:
        s.dark=s.accessed<=now()-timedelta(days=p.dark)
    total=sum(s.size for s in samples)
    dark=sum(s.size for s in samples if s.dark)
    q=request.GET.get('q','').strip().casefold()
    category=request.GET.get('category','')
    minimum=request.GET.get('minimum','')
    minsize=int(minimum) if minimum.isascii() and minimum.isdigit() and len(minimum)<16 else 0
    before=forms.DateField(required=False,input_formats=['%Y-%m-%d'])
    try:
        until=before.clean(request.GET.get('before'))
    except forms.ValidationError:
        until=None
    from django.utils.timezone import localdate
    inventory=[s for s in samples if (not category or s.category==category) and s.size>=minsize and (not until or localdate(s.accessed)<=until) and q in f'{s.title} {s.author} {s.digest}'.casefold()]
    groups=[]
    for title,size in [('Все наборы',total),('Без обращений',dark),('Архив',sum(s.size for s in samples if s.archived)),('Импорт CSV',sum(s.size for s in samples if s.category=='imported')),('Синтетические',sum(s.size for s in samples if s.category=='generated'))]:
        groups.append((title,size,size*p.price/1e9,size*p.energy/1e9,round(size*100/max(total,1))))
    copies=[]
    for name in snapshots.listing():
        try:
            kind='Инкрементальная' if snapshots.read(name)['base'] else 'Полная'
        except (InvalidToken,OSError,ValueError,zlib.error,KeyError):
            kind='Ошибка чтения'
        copies.append((name,kind,(snapshots.folder()/(name+'.bak')).stat().st_size))
    return render(request,'storage.html',dict(form=form,p=p,samples=samples,inventory=inventory,groups=groups,copies=copies,events=Paginator(Event.objects.order_by('-pk'),30).get_page(request.GET.get('page')),users=User.objects.count()))

urlpatterns += [path('storage/',storage),path('register/',register),path('about/',login_required(lambda r:render(r,'about.html',{'p':Policy.objects.get(pk=1)})))]


@login_required
def report(request):
    with lock,TinyDB(DATA/'runs.json',storage=History) as db:
        history=db.all()
    resp=HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition']='attachment; filename="experiments.csv"'
    resp.write('\ufeff')
    writer=csv.writer(resp,delimiter=';')
    writer.writerow(['Запуск','Дата','Набор','Seed','Порог','Глубина','Деревья','Модель','ROC-AUC','Ошибочные отказы %','Ошибочные выдачи %','Смена решения %','Обучение мс','Токсичность','Экологичность','Пик Python МиБ','Прогноз мс'])
    for h in history:
        for r in h['rows']:
            writer.writerow([h.doc_id,h['date'],h.get('sample') or 'auto',h['seed'],h['t'],h.get('depth',5),h.get('trees',60),r['name'],r['auc'],r['reject'],r['approve'],r['flip'],r['ms'],r['score'],round(100-r['score'],2),r.get('peak',''),r.get('predict','')])
    return resp
urlpatterns.append(path('report/',report))

def server_error(request):
    return HttpResponse('Операция не завершена. Проверьте доступ к файлам, свободное место и ключ хранилища. Не удаляйте базу и ключ. Вернитесь назад и проверьте журнал.',status=500)
handler500=server_error


