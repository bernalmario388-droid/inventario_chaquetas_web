from flask import Flask, render_template, request, redirect, url_for, send_file
import mysql.connector
import openpyxl
from io import BytesIO

app = Flask(__name__)

# conectarse a la base de datos
def obtener_conexion():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="13ECCI2-",
        database="inventario_chaquetas"
    )

# Página principal
@app.route('/')
def index():
    conexion = obtener_conexion()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT * FROM productos")
    productos = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('index.html', productos=productos)

# agregar productos
@app.route('/agregar', methods=['GET', 'POST'])
def agregar_producto():
    conexion = obtener_conexion()
    cursor = conexion.cursor(dictionary=True)

    # Obtener productos existentes para opción de actualizar
    cursor.execute("SELECT id_producto, nombre FROM productos")
    productos = cursor.fetchall()

    if request.method == 'POST':
        opcion = request.form['opcion']

        if opcion == 'nuevo':
            nombre = request.form['nombre']
            color = request.form['color']
            tipo = request.form['tipo']
            cantidad = int(request.form['cantidad'])
            precio_unitario = float(request.form['precio_unitario'])

            # Insertar nuevo producto
            cursor.execute("""
                INSERT INTO productos (nombre, color, tipo, cantidad, precio_unitario)
                VALUES (%s, %s, %s, %s, %s)
            """, (nombre, color, tipo, cantidad, precio_unitario))
            id_nuevo = cursor.lastrowid

            # Insertar tallas asociadas
            for talla in range(2, 15, 2):
                campo = f"talla_{talla}"
                if campo in request.form and request.form[campo]:
                    cantidad_talla = int(request.form[campo])
                    cursor.execute("""
                        INSERT INTO tallas (id_producto, talla, cantidad)
                        VALUES (%s, %s, %s)
                    """, (id_nuevo, talla, cantidad_talla))

        elif opcion == 'existente':
            id_producto = int(request.form['producto_existente'])
            total_nuevo = 0

            # Actualizar o insertar tallas
            for talla in range(2, 15, 2):
                campo = f"talla_{talla}"
                if campo in request.form and request.form[campo]:
                    cantidad_agregar = int(request.form[campo])
                    total_nuevo += cantidad_agregar

                    # Verificar si la talla ya existe
                    cursor.execute("""
                        SELECT * FROM tallas
                        WHERE id_producto = %s AND talla = %s
                    """, (id_producto, talla))
                    existe = cursor.fetchone()

                    if existe:
                        cursor.execute("""
                            UPDATE tallas
                            SET cantidad = cantidad + %s
                            WHERE id_producto = %s AND talla = %s
                        """, (cantidad_agregar, id_producto, talla))
                    else:
                        cursor.execute("""
                            INSERT INTO tallas (id_producto, talla, cantidad)
                            VALUES (%s, %s, %s)
                        """, (id_producto, talla, cantidad_agregar))

            # Actualizar cantidad total del producto
            cursor.execute("""
                UPDATE productos
                SET cantidad = cantidad + %s
                WHERE id_producto = %s
            """, (total_nuevo, id_producto))

        conexion.commit()
        cursor.close()
        conexion.close()
        return redirect('/')

    cursor.close()
    conexion.close()
    return render_template('agregar_producto.html', productos=productos)


# ver tallas de un producto
@app.route('/tallas/<int:id_producto>')
def ver_tallas(id_producto):
    conexion = obtener_conexion()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT nombre FROM productos WHERE id_producto = %s", (id_producto,))
    producto = cursor.fetchone()
    cursor.execute("SELECT talla, cantidad FROM tallas WHERE id_producto = %s ORDER BY talla", (id_producto,))
    tallas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('ver_tallas.html', producto=producto, tallas=tallas)

# registrar una venta
@app.route('/registrar_venta', methods=['GET', 'POST'])
def registrar_venta():
    conexion = obtener_conexion()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT id_producto, nombre FROM productos")
    productos = cursor.fetchall()

    id_producto_seleccionado = request.form.get('id_producto') if request.method == 'POST' else request.args.get('id_producto')
    tallas_disponibles = []

    if id_producto_seleccionado:
        cursor.execute("""
            SELECT talla FROM tallas
            WHERE id_producto = %s AND cantidad > 0
            ORDER BY talla
        """, (id_producto_seleccionado,))
        tallas_disponibles = [fila['talla'] for fila in cursor.fetchall()]

    if request.method == 'POST' and 'cantidad' in request.form:
        id_producto = int(request.form['id_producto'])
        talla = int(request.form['talla'])
        cantidad = int(request.form['cantidad'])

        cursor.execute("SELECT precio_unitario FROM productos WHERE id_producto = %s", (id_producto,))
        resultado = cursor.fetchone()

        cursor.execute("SELECT cantidad FROM tallas WHERE id_producto = %s AND talla = %s", (id_producto, talla))
        talla_actual = cursor.fetchone()

        if resultado and talla_actual and talla_actual['cantidad'] >= cantidad:
            valor_unitario = float(resultado['precio_unitario'])
            total = valor_unitario * cantidad

            cursor.execute("INSERT INTO ventas (fecha_venta, valor_total) VALUES (CURDATE(), %s)", (total,))
            id_venta = cursor.lastrowid

            cursor.execute("""
                INSERT INTO detalle_venta (id_venta, id_producto, talla, cantidad_vendida, valor_unitario)
                VALUES (%s, %s, %s, %s, %s)
            """, (id_venta, id_producto, talla, cantidad, valor_unitario))

            cursor.execute("""
                UPDATE tallas SET cantidad = cantidad - %s
                WHERE id_producto = %s AND talla = %s
            """, (cantidad, id_producto, talla))

            cursor.execute("""
                UPDATE productos SET cantidad = cantidad - %s
                WHERE id_producto = %s
            """, (cantidad, id_producto))

            conexion.commit()
            cursor.close()
            conexion.close()
            return redirect('/')
        else:
            error = "Cantidad no disponible para la talla seleccionada."
            return render_template('registrar_venta.html', productos=productos, tallas=[], error=error)

    cursor.close()
    conexion.close()
    return render_template('registrar_venta.html', productos=productos, tallas=tallas_disponibles, id_producto_seleccionado=id_producto_seleccionado)

# ver las ventas
@app.route('/ventas')
def ver_ventas():
    conexion = obtener_conexion()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT v.id_venta, v.fecha_venta, v.valor_total,
               p.nombre AS producto, dv.talla, dv.cantidad_vendida,
               dv.valor_unitario
        FROM ventas v
        JOIN detalle_venta dv ON v.id_venta = dv.id_venta
        JOIN productos p ON p.id_producto = dv.id_producto
        ORDER BY v.id_venta DESC
    """)
    ventas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('ventas.html', ventas=ventas)

# descargar ventas como Excel
@app.route('/descargar_ventas')
def descargar_ventas():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("""
        SELECT v.id_venta, v.fecha_venta, p.nombre, dv.talla, dv.cantidad_vendida, dv.valor_unitario, 
               (dv.cantidad_vendida * dv.valor_unitario) AS total
        FROM ventas v
        JOIN detalle_venta dv ON v.id_venta = dv.id_venta
        JOIN productos p ON p.id_producto = dv.id_producto
        ORDER BY v.id_venta
    """)
    ventas = cursor.fetchall()
    cursor.close()
    conexion.close()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ventas"
    ws.append(["ID Venta", "Fecha", "Producto", "Talla", "Cantidad", "Precio Unitario", "Total"])

    for fila in ventas:
        ws.append(fila)

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(output, download_name="ventas.xlsx", as_attachment=True)

# vaciar ventas
@app.route('/vaciar_ventas')
def vaciar_ventas():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM detalle_venta")
    cursor.execute("DELETE FROM ventas")
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect('/ventas')

# resumen de inventario
@app.route('/resumen')
def resumen():
    conexion = obtener_conexion()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT p.id_producto, p.nombre, p.cantidad AS total,
               IFNULL(SUM(t.cantidad), 0) AS cantidad_por_talla
        FROM productos p
        LEFT JOIN tallas t ON p.id_producto = t.id_producto
        GROUP BY p.id_producto
    """)
    resumen = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('resumen.html', resumen=resumen)

# ejecutar app
if __name__ == '__main__':
    app.run(debug=True)