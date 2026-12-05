import uuid
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('auth', '0012_alter_user_first_name_max_length'), ('transactions', '0003_paymentaccount_background')]
    operations = [
        migrations.CreateModel(name='Wallet', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('balance', models.DecimalField(decimal_places=2, default=0, max_digits=12)), ('updated_at', models.DateTimeField(auto_now=True)), ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='wallet', to='auth.user'))]),
        migrations.CreateModel(name='WalletEntry', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('reference', models.CharField(default=uuid.uuid4, max_length=40, unique=True)), ('kind', models.CharField(choices=[('deposit', 'Deposit'), ('purchase', 'Purchase'), ('withdrawal', 'Withdrawal'), ('refund', 'Refund')], max_length=12)), ('status', models.CharField(choices=[('pending', 'Pending'), ('success', 'Success'), ('failed', 'Failed')], default='pending', max_length=10)), ('amount', models.DecimalField(decimal_places=2, max_digits=12)), ('description', models.CharField(blank=True, max_length=255)), ('created_at', models.DateTimeField(auto_now_add=True)), ('wallet', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='entries', to='transactions.wallet'))], options={'ordering': ['-created_at']}),
    ]
