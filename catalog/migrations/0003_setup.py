from django.db import migrations
def populate(apps,schema_editor):
    from django.contrib.auth.models import Group
    for name in ['Аналитик','Аудитор']:
        Group.objects.get_or_create(name=name)
    Sample=apps.get_model('catalog','Sample')
    import json
    for s in Sample.objects.all():
        s.size=len(json.dumps(s.records,separators=(',',':')).encode())
        s.category='imported' if s.title.lower().endswith('.csv') else 'generated'
        s.save()
class Migration(migrations.Migration):
    dependencies=[('catalog','0002_event_policy_sample_accessed_sample_archived_and_more'),('auth','0012_alter_user_first_name_max_length')]
    operations=[migrations.RunPython(populate,migrations.RunPython.noop)]
