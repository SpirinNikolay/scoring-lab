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
            print(rows)
