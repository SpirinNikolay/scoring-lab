from datetime import timedelta
from django.utils.timezone import now
from django.http import HttpResponseForbidden
from django.contrib import messages
from django.shortcuts import redirect
from django.contrib.auth.models import User
from django.db.models import ProtectedError
from django.db import transaction
from django import forms
from cryptography.fernet import InvalidToken
import sqlite3,zlib
from catalog.models import Sample,Event,Policy
from vault import mutex

def log(actor,detail):
    Event.objects.create(actor=str(actor),detail=detail)

def archive():
    p,_=Policy.objects.get_or_create(pk=1)
    for category,days in [('generated',p.generated),('imported',p.imported)]:
        stale=Sample.objects.filter(category=category,archived=False,accessed__lte=now()-timedelta(days=days))
        for pk in stale.values_list('pk',flat=True):
            Sample.objects.filter(pk=pk).update(archived=True,modified=now())
            log('Система',f'Архив по сроку · набор {pk}')
    return p

class Control:
    def __init__(self,get_response):
        self.next=get_response
    def __call__(self,r):
        if r.path.startswith('/static/'):
            return self.next(r)
        with mutex:
            u=r.user
            actor=u.get_username() or 'Гость'
            r.manager=u.is_superuser
            r.editor=r.manager or (u.is_authenticated and u.groups.filter(name='Аналитик').exists())
            if u.is_authenticated:
                archive()
                if (r.path.startswith('/admin/') and not r.manager) or (r.method=='POST' and r.path not in ('/logout/','/login/') and (not r.editor or (r.path=='/storage/' and not r.manager))):
                    log(actor,'Отказ в доступе '+r.path)
                    return HttpResponseForbidden('Недостаточно прав. Вернитесь на предыдущую страницу.')
            response=self.next(r)
            if u.is_authenticated or r.path=='/login/':
                target=r.POST.get('op','')[:40] if r.method=='POST' else ''
                log(actor if actor!='Гость' else (r.user.get_username() or actor),f'{r.method} {r.path} {target} → {response.status_code}')
            return response

class Config(forms.ModelForm):
    class Meta:
        model=Policy
        fields='generated imported dark price energy source author'.split()
        labels=dict(zip(fields,['Архив синтетических наборов, дней','Архив CSV, дней','Неактивность, дней','₽ за ГБ в месяц','кВт·ч за ГБ в месяц','Источник тарифов или допущение','Об авторе · ФИО, группа, вуз, контакт, опыт, даты работы']))
    def clean(self):
        d=super().clean()
        for k in ('generated','imported','dark'):
            if not 1<=d.get(k,0)<=36500:
                self.add_error(k,'Укажите от 1 до 36 500 дней')
        for k in ('price','energy'):
            if not 0<=d.get(k,-1)<=1e9:
                self.add_error(k,'Допустимо от 0 до 1 млрд')
        if (d.get('price') or d.get('energy')) and not d.get('source'):
            self.add_error('source','Укажите источник')
        return d
