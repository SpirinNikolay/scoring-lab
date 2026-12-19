from django.db import models

class Sample(models.Model):
    title=models.CharField(max_length=100)
    digest=models.CharField(max_length=64,db_index=True)
    records=models.JSONField()
    author=models.CharField(max_length=150)
    created=models.DateTimeField(auto_now_add=True)
    action=models.CharField(max_length=150)
    parent=models.ForeignKey('self',null=True,on_delete=models.PROTECT)
    def __str__(self):
        return f'{self.title} · №{self.pk}'
