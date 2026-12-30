import random

from locust import HttpUser, constant, task


class Dashboard(HttpUser):
    """Un usuario que abre el listado de pagos, espera la respuesta y lo vuelve a abrir."""

    wait_time = constant(0.1)

    @task
    def big_merchant(self):
        self.client.get("/comercios/1/pagos", name="comercio grande")

    @task
    def small_merchant(self):
        merchant_id = random.randint(2, 500)
        self.client.get(f"/comercios/{merchant_id}/pagos", name="comercio chico")
