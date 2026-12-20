from django.db import models
from django.utils import timezone
from vault import cipher
import json

class ProtectedRows(models.JSONField):
    def from_db_value(self,value,expression,connection):
        v=super().from_db_value(value,expression,connection)
        return json.loads(cipher().decrypt(v.encode())) if isinstance(v,str) else v
    def get_prep_value(self,value):
        if isinstance(value,list):
            return cipher().encrypt(json.dumps(value,separators=(',',':')).encode()).decode()
        return value

class ProtectedText(models.TextField):
    def from_db_value(self,value,expression,connection):
        if value and value.startswith('sealed:'):
            return cipher().decrypt(value[7:].encode()).decode()
        return value

    def get_prep_value(self,value):
        if not value:
            return value
        return 'sealed:'+cipher().encrypt(str(value).encode()).decode()

class Event(models.Model):
    at=models.DateTimeField(auto_now_add=True)
    actor=ProtectedText()
    detail=ProtectedText()

class Policy(models.Model):
    generated=models.PositiveIntegerField(default=90)
    imported=models.PositiveIntegerField(default=180)
    dark=models.PositiveIntegerField(default=30)
    price=models.FloatField(default=0)
    energy=models.FloatField(default=0)
    source=models.CharField(max_length=300,blank=True)
    author=ProtectedText(blank=True)


class Sample(models.Model):
    title=ProtectedText()
    digest=models.CharField(max_length=64,db_index=True)
    records=ProtectedRows()
    category=models.CharField(max_length=16,default='generated')
    accessed=models.DateTimeField(default=timezone.now)
    modified=models.DateTimeField(auto_now=True)
    size=models.PositiveIntegerField(default=0)
    archived=models.BooleanField(default=False)
    author=ProtectedText()
    created=models.DateTimeField(auto_now_add=True)
    action=models.CharField(max_length=150)
    parent=models.ForeignKey('self',null=True,on_delete=models.PROTECT)
    def __str__(self):
        return f'{self.title} · №{self.pk}'


