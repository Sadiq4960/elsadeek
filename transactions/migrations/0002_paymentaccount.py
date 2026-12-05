from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('transactions', '0001_initial')]

    operations = [
        migrations.CreateModel(
            name='PaymentAccount',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('opay', models.CharField(default='8012345678', max_length=20)),
                ('palmpay', models.CharField(default='9021345678', max_length=20)),
                ('moniepoint', models.CharField(default='7031234567', max_length=20)),
            ],
        ),
    ]
