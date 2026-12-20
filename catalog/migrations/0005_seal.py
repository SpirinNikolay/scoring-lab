from django.db import migrations

def seal(apps,schema_editor):
    for model,fields in [('Event',['actor','detail']),('Policy',['author']),('Sample',['author','title'])]:
        items=apps.get_model('catalog',model).objects
        for row in items.only(*fields).iterator():
            row.save(update_fields=fields)

class Migration(migrations.Migration):
    dependencies=[('catalog','0004_alter_event_actor_alter_event_detail_and_more')]
    operations=[migrations.RunPython(seal)]
