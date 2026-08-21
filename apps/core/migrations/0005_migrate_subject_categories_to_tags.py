from django.db import migrations


def migrate_categories_to_tags(apps, schema_editor):
    SubjectCategory = apps.get_model("core", "SubjectCategory")
    SubjectTag = apps.get_model("core", "SubjectTag")
    Creator = apps.get_model("core", "Creator")

    cat_to_tag = {}
    for cat in SubjectCategory.objects.all():
        tag, _ = SubjectTag.objects.get_or_create(
            slug=cat.slug,
            defaults={
                "id": cat.id,
                "label": cat.label,
                "tier": "PILLAR",
                "parent": None,
            },
        )
        cat_to_tag[cat.pk] = tag

    for creator in Creator.objects.prefetch_related("categories").all():
        tags_to_add = [
            cat_to_tag[cat.pk]
            for cat in creator.categories.all()
            if cat.pk in cat_to_tag
        ]
        if tags_to_add:
            creator.tags.add(*tags_to_add)


def reverse_migrate_tags(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_alter_socialplatform_options_and_more"),
    ]

    operations = [
        migrations.RunPython(migrate_categories_to_tags, reverse_migrate_tags),
    ]
