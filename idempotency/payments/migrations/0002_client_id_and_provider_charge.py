from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("payments", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProviderCharge",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("idempotency_key", models.CharField(max_length=100, null=True, unique=True)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=10)),
            ],
        ),
        # Los pagos que ya existían quedan con el cliente "demo"
        migrations.AddField(
            model_name="payment",
            name="client_id",
            field=models.CharField(default="demo", max_length=50),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="payment",
            name="idempotency_key",
            field=models.UUIDField(),
        ),
        migrations.AlterField(
            model_name="payment",
            name="status",
            field=models.CharField(
                choices=[("pending", "Pending"), ("paid", "Paid")],
                default="pending",
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="payment",
            constraint=models.UniqueConstraint(
                fields=("client_id", "idempotency_key"), name="unique_key_per_client"
            ),
        ),
    ]
