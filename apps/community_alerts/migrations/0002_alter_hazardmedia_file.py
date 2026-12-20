import apps.community_alerts.models
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("community_alerts", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="hazardmedia",
            name="file",
            field=models.FileField(
                upload_to=apps.community_alerts.models.hazard_media_upload_path
            ),
        ),
    ]
