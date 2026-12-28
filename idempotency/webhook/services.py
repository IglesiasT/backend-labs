from payments.services import mark_as_paid


def apply_payment_update(data):
    """
    Lógica de negocio que se ejecuta cuando se recibe un evento de pago.
    Acá solo marca el pago como paid; podría también actualizar el pedido, mandar un mail, etc.
    """
    print(f"Aplicando actualización de pago con los datos: {data}")
    if data["status"] == "approved":
        mark_as_paid(data["payment_id"])
