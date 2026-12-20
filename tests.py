from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth.models import User

class Scenario(TestCase):
    def test_trial(self):
        self.assertEqual(self.client.get('/').status_code,302)
        self.client.force_login(User.objects.create_user('test',is_superuser=True))
        with TemporaryDirectory() as tmp, patch('urls.DATA',Path(tmp)):
            self.assertTrue(self.client.post('/',{'seed':42,'threshold':0}).context['form'].errors)
            response=self.client.post('/',{'seed':42,'threshold':35},follow=True)
            self.assertContains(response,'Случайный лес')
            rows=response.context['run']['rows']
            self.assertEqual(len(rows),3)
            self.assertEqual(len(self.client.get('/report/').content.splitlines()),4)
            for model in rows:
                self.assertEqual(model['scenarios'][1][-1],model['score'])
            for row in rows:
                self.assertGreater(row['peak'],0)
                self.assertGreaterEqual(row['predict'],0)
                self.assertEqual(sum(row['matrix']),2500)
                self.assertTrue(0<=row['score']<=100)

    def test_samples(self):
        self.client.force_login(User.objects.create_user('analyst',is_superuser=True))
        from django.core.files.uploadedfile import SimpleUploadedFile
        content=b'income,amount,load,late,default\n'+b'10000,5000,0.2,0,1\n20000,1000,0.1,1,0\n'*10
        with TemporaryDirectory() as tmp, patch('urls.DATA',Path(tmp)):
            self.assertContains(self.client.get('/samples/'),'CSV')
            response=self.client.post('/samples/',{'csv':SimpleUploadedFile('a.csv',content)},follow=True)
            self.assertContains(response,'Найдено 20')
            url=response.request['PATH_INFO']
            self.assertEqual(self.client.get(url+'?out=1&download=1').content.count(b'\n'),11)
            self.assertContains(self.client.post(url,{'row':1,'remove':'1'},follow=True),'Найдено 19')
            for t in (30,50):
                response=self.client.post('/',dict(seed=42,threshold=t,sample=1,trees=3),follow=True)
                self.assertContains(response,'polyline')
            self.assertContains(self.client.get('/?id=2&compare=1'),'Δ в карточках')

from django.test import TransactionTestCase
from django.utils import timezone
from datetime import timedelta
from catalog.models import Sample
from cryptography.fernet import InvalidToken
import snapshots, vault, json, hashlib, sqlite3

class Recovery(TransactionTestCase):
    def test_chain(self):
        with TemporaryDirectory() as root, patch('snapshots.DATA',Path(root)), patch('vault.DATA',Path(root)), patch('urls.DATA',Path(root)):
            self.client.force_login(User.objects.create_user('root',is_superuser=True))
            self.assertContains(self.client.get('/storage/'),'Журнал')
            self.client.post('/samples/',{'seed':42})
            s=Sample.objects.get()
            vault.History(Path(root)/'runs.json').write({'_default':{'1':{'seed':42}}})
            self.assertEqual(self.client.post('/storage/',{'op':'full'}).status_code,302)
            first=snapshots.listing()[0]
            Sample.objects.update(accessed=timezone.now()-timedelta(days=95))
            self.assertContains(self.client.get('/storage/'),'Кандидат')
            self.assertTrue(Sample.objects.get().archived)
            self.assertEqual(self.client.post('/storage/',{'op':'increment'}).status_code,302)
            last=snapshots.listing()[0]
            self.assertEqual(snapshots.read(last)['base'],first)
            self.client.post('/storage/',{'op':'delete','name':s.pk})
            self.assertTrue(Sample.objects.exists())
            self.client.post('/storage/',{'op':'delete','name':s.pk,'confirm':'yes'})
            self.assertFalse(Sample.objects.exists())
            for key,archived in [(first,0),(last,1)]:
                restored=snapshots.restore(key).split()[0]
                folder=Path(root)/restored
                db=sqlite3.connect(folder/'app.sqlite3')
                try:
                    self.assertEqual(db.execute('select archived from catalog_sample').fetchone()[0],archived)
                finally:
                    db.close()
                self.assertEqual(vault.History(folder/'runs.json').read()['_default']['1']['seed'],42)
            (snapshots.folder()/(first+'.bak')).write_bytes(b'bad')
            self.assertRaises(InvalidToken,snapshots.restore,last)
    def test_roles(self):
        u=User.objects.create_user('viewer')
        self.client.force_login(u)
        self.assertContains(self.client.get('/about/'),'Об авторе')
        for path in ['/','/samples/','/storage/']:
            self.assertEqual(self.client.post(path,{}).status_code,403)
        from django.contrib.auth.models import Group
        u.groups.add(Group.objects.get_or_create(name='Аналитик')[0])
        self.assertEqual(self.client.post('/storage/',{}).status_code,403)
        self.assertEqual(self.client.post('/samples/',{}).status_code,200)

class FinalChecks(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('manager',is_superuser=True))

    def test_profile_and_tariffs(self):
        from django.db import connection
        result=self.client.post('/storage/',dict(op='config',generated=90,imported=180,dark=30,price=2.376,energy=.000468,source='Example',author='Example Author'),follow=True)
        self.assertContains(result,'Example Author')
        self.assertContains(self.client.get('/about/'),'Example Author')
        with connection.cursor() as c:
            c.execute('SELECT author FROM catalog_policy')
            self.assertTrue(c.fetchone()[0].startswith('sealed:'))
            c.execute('SELECT actor,detail FROM catalog_event')
            self.assertTrue(all(v.startswith('sealed:') for row in c.fetchall() for v in row))

    def test_catalog_filters(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        content=b'income,amount,load,late,default\n'+b'10000,5000,0.2,0,1\n20000,1000,0.1,1,0\n'*10
        for _ in range(2):
            self.client.post('/samples/',{'csv':SimpleUploadedFile('audit.csv',content)})
        self.assertEqual(Sample.objects.count(),1)
        self.assertEqual(self.client.get('/storage/?q=audit&category=imported').context['inventory'][0].title,'audit.csv')
        self.assertEqual(self.client.get('/storage/?minimum=9999999').context['inventory'],[])
        self.assertEqual(self.client.get('/samples/1/').context['repeated'],18)
        self.assertEqual(self.client.get('/storage/?before=2000-01-01').context['inventory'],[])

    def test_invalid_upload(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        response=self.client.post('/samples/',{'csv':SimpleUploadedFile('bad.csv',b'wrong\n-1')})
        self.assertContains(response,'Проверьте формат')
        self.assertFalse(Sample.objects.exists())

