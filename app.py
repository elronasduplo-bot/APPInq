import os
import urllib.parse
from datetime import datetime
import smtplib
from email.mime.text import MIMEText

from flask import Flask, render_template, request, redirect, url_for
import mysql.connector
from apscheduler.schedulers.background import BackgroundScheduler
from pywebpush import webpush

app = Flask(__name__)

subscriptions = []

# 🔐 Credenciales desde Variables de Entorno (o valores por defecto)
VAPID_PUBLIC = os.environ.get("VAPID_PUBLIC", "BPJAw2XqrepwgtJBe_f7fkgWxpKSHhC1c4z5YfonjFMkuHf2ThJlTb1qHbNm9uFiX2FVP5XIiA3PaoH52lDOiLA=")
VAPID_PRIVATE = os.environ.get("VAPID_PRIVATE", """MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgWIsbiXwXRcIatteK
2ncY6/iopG4LWLdKcEGlRCEAw3mhRANCAATyQMNl6q3qcILSQXv3+35IFsaSkh4Q
tXOM+WH6J4xTJLh39k4SZU29ah2zZvbhYl9hVT+VyIgNz2qB+dpQzoiw""")

EMAIL_REMITENTE = os.environ.get("EMAIL_REMITENTE", "correoapkinquilinos@gmail.com")
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD", "idlc qozo lmvo odlv")

# 🔌 Conexión a Base de Datos adaptada para Railway
def get_db_connection():
    return mysql.connector.connect(
        host=os.environ.get("MYSQLHOST", "localhost"),
        user=os.environ.get("MYSQLUSER", "appuser"),
        password=os.environ.get("MYSQLPASSWORD", "123456"),
        database=os.environ.get("MYSQLDATABASE", "sistema_inquilinos"),
        port=int(os.environ.get("MYSQLPORT", 3306))
    )

# 🧠 SUMAR MES
def sumar_mes(fecha):
    mes = fecha.month + 1
    año = fecha.year

    if mes > 12:
        mes = 1
        año += 1

    try:
        return fecha.replace(year=año, month=mes)
    except:
        return fecha.replace(year=año, month=mes, day=28)

# 🧠 CALCULAR PRÓXIMO PAGO
def calcular_fecha_pago(i, hoy):
    fecha_base = i.get("ultimo_pago") or i["fecha_ingreso"]

    if hasattr(fecha_base, "date"):
        fecha_base = fecha_base.date()

    fecha_pago = fecha_base

    while True:
        siguiente = sumar_mes(fecha_pago)
        if siguiente > hoy:
            break
        fecha_pago = siguiente

    return fecha_pago

# 📧 CORREO
def enviar_correo(destinatario, nombre, tipo="proximo"):
    texto = f"Hola saludos {nombre}, te escribo para recordarte que tu pago de tu alquiler esta próximo o esta en fecha, por favor revisa tu fecha de pago según tu contrato y si estas en días pago por favor cancela por los medios correspondiente... Att: administracion"

    mensaje = MIMEText(texto)
    mensaje["Subject"] = "Aviso de pago"
    mensaje["From"] = EMAIL_REMITENTE
    mensaje["To"] = destinatario

    try:
        servidor = smtplib.SMTP("smtp.gmail.com", 587)
        servidor.starttls()
        servidor.login(EMAIL_REMITENTE, EMAIL_PASSWORD)
        servidor.send_message(mensaje)
        servidor.quit()
        return True
    except Exception as e:
        print(f"Error al enviar correo: {e}")
        return False

# 🔔 PUSH
def enviar_notificacion(mensaje):
    for sub in subscriptions:
        try:
            webpush(
                subscription_info=sub,
                data=mensaje,
                vapid_private_key=VAPID_PRIVATE,
                vapid_claims={"sub": f"mailto:{EMAIL_REMITENTE}"}
            )
        except Exception as e:
            print(f"Error en notificación push: {e}")

# 🔥 VERIFICAR PAGOS
def verificar_pagos():
    print("🔄 Verificando pagos...")
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM Inquilino")
        inquilinos = cursor.fetchall()

        hoy = datetime.now().date()

        for i in inquilinos:
            fecha_pago = calcular_fecha_pago(i, hoy)
            dias_restantes = (fecha_pago - hoy).days

            print(f"{i['nombres']} → {dias_restantes}")

            if i["correo"]:
                if dias_restantes == 5:
                    enviar_correo(i["correo"], i["nombres"], "proximo")
                    enviar_notificacion(f"{i['nombres']} paga en 5 días")
                elif dias_restantes == 0:
                    enviar_correo(i["correo"], i["nombres"], "hoy")
                    enviar_notificacion(f"{i['nombres']} debe pagar HOY")
                elif dias_restantes == -5:
                    enviar_correo(i["correo"], i["nombres"], "atrasado")
                    enviar_notificacion(f"{i['nombres']} está atrasado")

        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error en verificación de pagos: {e}")

# 🏠 INDEX
@app.route("/")
def index():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM Inquilino ORDER BY id DESC")
    inquilinos = cursor.fetchall()

    hoy = datetime.now().date()

    for i in inquilinos:
        fecha_pago = calcular_fecha_pago(i, hoy)
        dias_restantes = (fecha_pago - hoy).days

        i["fecha_pago"] = fecha_pago
        i["dias_restantes"] = dias_restantes

        if i.get("ultimo_pago"):
            fecha_real = i["ultimo_pago"]
            if hasattr(fecha_real, "date"):
                fecha_real = fecha_real.date()
            i["ya_pago"] = fecha_real > hoy
        else:
            i["ya_pago"] = False

        if dias_restantes < 0:
            i["estado_color"] = "red"
        elif dias_restantes <= 5:
            i["estado_color"] = "orange"
        else:
            i["estado_color"] = "green"

        if i.get("telefono"):
            mensaje = f"Hola saludos {i['nombres']}, te escribo para recordarte que tu pago de tu alquiler esta próximo o esta en fecha, por favor revisa tu fecha de pago según tu contrato y si estas en días pago por favor cancela por los medios correspondiente... Att: administracion"
            mensaje_encoded = urllib.parse.quote(mensaje)

            numero = i["telefono"]
            if numero.startswith("0"):
                numero = "593" + numero[1:]

            i["whatsapp_link"] = f"https://wa.me/{numero}?text={mensaje_encoded}"
        else:
            i["whatsapp_link"] = None

    cursor.close()
    conn.close()

    return render_template("index.html", inquilinos=inquilinos)

# ➕ AGREGAR
@app.route("/agregar", methods=["GET", "POST"])
def agregar():
    if request.method == "POST":
        data = request.form

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO Inquilino (nombres, apellidos, cedula, correo, telefono, fecha_ingreso, lugar)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            data["nombres"], data["apellidos"], data["cedula"],
            data["correo"], data["telefono"], data["fecha_ingreso"], data["lugar"]
        ))

        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for("index"))

    return render_template("agregar.html", inquilino=None)

# ✔ PAGADO
@app.route("/marcar_pagado/<int:id>")
def marcar_pagado(id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM Inquilino WHERE id = %s", (id,))
    i = cursor.fetchone()

    hoy = datetime.now().date()
    fecha_pago_actual = calcular_fecha_pago(i, hoy)
    siguiente_pago = sumar_mes(fecha_pago_actual)

    cursor2 = conn.cursor()
    cursor2.execute("""
        UPDATE Inquilino 
        SET ultimo_pago = %s
        WHERE id = %s
    """, (siguiente_pago, id))

    conn.commit()

    cursor.close()
    cursor2.close()
    conn.close()

    return redirect(url_for("index"))

# 📧 REENVIAR
@app.route("/reenviar_correo/<int:id>")
def reenviar_correo(id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM Inquilino WHERE id = %s", (id,))
    i = cursor.fetchone()

    if i and i["correo"]:
        enviar_correo(i["correo"], i["nombres"])

    cursor.close()
    conn.close()

    return redirect(url_for("index"))

# ❌ ELIMINAR
@app.route("/eliminar/<int:id>")
def eliminar(id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM Inquilino WHERE id = %s", (id,))
    conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("index"))

@app.route("/editar/<int:id>", methods=["GET", "POST"])
def editar(id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":
        data = request.form

        cursor.execute("""
            UPDATE Inquilino
            SET nombres=%s, apellidos=%s, cedula=%s, correo=%s, telefono=%s, fecha_ingreso=%s, lugar=%s
            WHERE id=%s
        """, (
            data["nombres"], data["apellidos"], data["cedula"],
            data["correo"], data["telefono"], data["fecha_ingreso"], data["lugar"], id
        ))

        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for("index"))

    cursor.execute("SELECT * FROM Inquilino WHERE id = %s", (id,))
    inquilino = cursor.fetchone()

    cursor.close()
    conn.close()

    return render_template("agregar.html", inquilino=inquilino)

# 🔔 SUBSCRIBE
@app.route("/subscribe", methods=["POST"])
def subscribe():
    sub = request.get_json()
    if sub not in subscriptions:
        subscriptions.append(sub)
    return {"status": "ok"}

# ⏰ SCHEDULER
scheduler = BackgroundScheduler()
scheduler.add_job(verificar_pagos, "cron", hour=8)
scheduler.add_job(verificar_pagos, "cron", hour=18)
scheduler.start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)