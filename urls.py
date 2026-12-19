from threading import Lock
from datetime import datetime
from django.contrib import admin
from django.contrib.auth.views import LoginView,LogoutView
from django.contrib.auth.decorators import login_required
from django.shortcuts import render,redirect
from django.urls import path
from django import forms
from django.utils.timezone import localtime
from tinydb import TinyDB
from settings import DATA
from experiment import benchmark

lock=Lock()
class Trial(forms.Form):
    seed=forms.IntegerField(label='Номер выборки',min_value=0,max_value=999999,initial=42)
    threshold=forms.IntegerField(label='Порог отказа, %',min_value=1,max_value=99,initial=35)

@login_required
def home(request):
    form=Trial(request.POST if request.method=='POST' else None)
    if form.is_valid():
        seed,t=form.cleaned_data.values()
        rows=benchmark(seed,t/100)
        with lock,TinyDB(DATA/'runs.json') as db:
            i=db.insert(dict(seed=seed,t=t,rows=rows,user=request.user.username,date=localtime().strftime('%d.%m.%Y %H:%M')))
        return redirect('/?id='+str(i))
    with lock,TinyDB(DATA/'runs.json') as db:
        history=list(reversed(db.all()))
    chosen=next((r for r in history if str(r.doc_id)==request.GET.get('id')),history[0] if history else None)
    if chosen and not form.is_bound:
        form=Trial(initial={'seed':chosen['seed'],'threshold':chosen['t']})
    return render(request,'lab.html',dict(form=form,run=chosen,history=history))

urlpatterns=[path('',home),path('login/',LoginView.as_view(template_name='lab.html')),path('logout/',LogoutView.as_view()),path('admin/',admin.site.urls)]
