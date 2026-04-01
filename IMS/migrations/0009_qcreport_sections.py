from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("IMS", "0008_granular_roles"),
    ]

    operations = [
        migrations.AddField(
            model_name="qcreport",
            name="diagnosis",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="qcreport",
            name="findings",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="qcreport",
            name="actions_taken",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="qcreport",
            name="recommendations",
            field=models.TextField(blank=True, null=True),
        ),
    ]
