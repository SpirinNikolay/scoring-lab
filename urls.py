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
    sample=Sample.objects.create(title=title,records=rows,digest=digest,author=request.user.username,action=action,parent=parent)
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
    return render(request,'catalog.html',dict(samples=Sample.objects.defer('records').order_by('-pk')))

@login_required
def table(request,pk):
    s=get_object_or_404(Sample,pk=pk)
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
    return render(request,'table.html',dict(sample=s,page=Paginator(data,25).get_page(request.GET.get('page')),params=params.urlencode(),labels=labels,order=order))

lock=Lock()
class Trial(forms.Form):
    sample=forms.ModelChoiceField(queryset=Sample.objects.defer('records').order_by('-pk'),required=False,label='Набор',empty_label='Генерировать заново')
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
            from experiment import benchmark
            rows=benchmark(seed,t/100,records,depth,trees)
            with lock,TinyDB(DATA/'runs.json') as db:
                i=db.insert(dict(seed=seed,t=t,rows=rows,user=request.user.username,date=localtime().strftime('%d.%m.%Y %H:%M'),sample=sample.pk if sample else None,n=len(records) if records else 10000,depth=depth,trees=trees))
            return redirect('/?id='+str(i))
    with lock,TinyDB(DATA/'runs.json') as db:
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
    return render(request,'lab.html',dict(form=form,run=chosen,history=history,other=other))

urlpatterns=[path('',home),path('login/',LoginView.as_view(template_name='lab.html')),path('logout/',LogoutView.as_view()),path('admin/',admin.site.urls)]


urlpatterns += [path('samples/',catalog),path('samples/<int:pk>/',table,name='table')]
