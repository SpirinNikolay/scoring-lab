from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth.models import User

class Scenario(TestCase):
    def test_trial(self):
        self.assertEqual(self.client.get('/').status_code,302)
        self.client.force_login(User.objects.create_user('test'))
        with TemporaryDirectory() as tmp, patch('urls.DATA',Path(tmp)):
            self.assertTrue(self.client.post('/',{'seed':42,'threshold':0}).context['form'].errors)
            response=self.client.post('/',{'seed':42,'threshold':35},follow=True)
            self.assertContains(response,'Случайный лес')
            rows=response.context['run']['rows']
            self.assertEqual(len(rows),3)
            for row in rows:
                self.assertEqual(sum(row['matrix']),2500)
                self.assertTrue(0<=row['score']<=100)

    def test_samples(self):
        self.client.force_login(User.objects.create_user('analyst'))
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
