from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('transactions', '0002_paymentaccount')]

    operations = [
        migrations.AddField(
            model_name='paymentaccount',
            name='background_color',
            field=models.CharField(default='#05110D', max_length=7),
        ),
        migrations.AddField(
            model_name='paymentaccount',
            name='background_image_url',
            field=models.URLField(blank=True, default=''),
        ),
    ]
