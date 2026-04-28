from flask import Flask, render_template, request, redirect, url_for, session, flash
from database import init_db, get_db_connection

app = Flask(__name__)
app.secret_key = 'super_secret_key_for_retail_system'

# Initialize database on startup
init_db()

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ?', (username, password)).fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials, please try again.', 'error')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session: return redirect(url_for('login'))
    
    conn = get_db_connection()
    # Total Sales
    total_sales_row = conn.execute('SELECT SUM(total_amount) as total FROM sales').fetchone()
    total_sales = total_sales_row['total'] if total_sales_row['total'] else 0.0
    
    # Total Products
    total_products_row = conn.execute('SELECT COUNT(*) as count FROM products').fetchone()
    total_products = total_products_row['count']
    
    # Low Stock (quantity < 10)
    low_stock_row = conn.execute('SELECT COUNT(*) as count FROM products WHERE quantity < 10').fetchone()
    low_stock = low_stock_row['count']
    
    # Recent Sales
    recent_sales = conn.execute('''
        SELECT s.id, s.date, c.name as customer_name, s.total_amount 
        FROM sales s 
        LEFT JOIN customers c ON s.customer_id = c.id 
        ORDER BY s.date DESC LIMIT 5
    ''').fetchall()
    
    conn.close()
    return render_template('dashboard.html', total_sales=total_sales, total_products=total_products, low_stock=low_stock, recent_sales=recent_sales)

@app.route('/products', methods=['GET', 'POST'])
def products():
    if 'user_id' not in session: return redirect(url_for('login'))
    conn = get_db_connection()
    
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            name = request.form['name']
            price = float(request.form['price'])
            quantity = int(request.form['quantity'])
            conn.execute('INSERT INTO products (name, price, quantity) VALUES (?, ?, ?)', (name, price, quantity))
        elif action == 'edit':
            p_id = request.form['id']
            name = request.form['name']
            price = float(request.form['price'])
            quantity = int(request.form['quantity'])
            conn.execute('UPDATE products SET name=?, price=?, quantity=? WHERE id=?', (name, price, quantity, p_id))
        elif action == 'delete':
            p_id = request.form['id']
            conn.execute('DELETE FROM products WHERE id=?', (p_id,))
        conn.commit()
        return redirect(url_for('products'))
        
    products_list = conn.execute('SELECT * FROM products').fetchall()
    conn.close()
    return render_template('products.html', products=products_list)

@app.route('/stock', methods=['GET', 'POST'])
def stock():
    if 'user_id' not in session: return redirect(url_for('login'))
    conn = get_db_connection()
    
    if request.method == 'POST':
        product_id = request.form['product_id']
        operation = request.form['operation']
        qty = int(request.form['quantity'])
        
        # Get current stock
        product = conn.execute('SELECT quantity FROM products WHERE id = ?', (product_id,)).fetchone()
        if product:
            current_qty = product['quantity']
            new_qty = current_qty + qty if operation == 'in' else current_qty - qty
            if new_qty < 0: new_qty = 0 # Prevent negative stock
            
            conn.execute('UPDATE products SET quantity = ? WHERE id = ?', (new_qty, product_id))
            conn.commit()
            flash('Stock updated successfully!', 'success')
            
        return redirect(url_for('stock'))
        
    products_list = conn.execute('SELECT * FROM products').fetchall()
    conn.close()
    return render_template('stock.html', products=products_list)

@app.route('/sales', methods=['GET', 'POST'])
def sales():
    if 'user_id' not in session: return redirect(url_for('login'))
    conn = get_db_connection()
    
    if request.method == 'POST':
        # Simple form submission for sale: customer_id, product_id[], quantity[]
        customer_id = request.form.get('customer_id')
        if not customer_id: customer_id = None
        
        product_ids = request.form.getlist('product_id[]')
        quantities = request.form.getlist('quantity[]')
        
        total_amount = 0.0
        sale_items = []
        
        # Check stock and calculate total
        for p_id, q_str in zip(product_ids, quantities):
            q = int(q_str)
            if q > 0:
                p = conn.execute('SELECT price, quantity FROM products WHERE id = ?', (p_id,)).fetchone()
                if p and p['quantity'] >= q:
                    price = p['price']
                    total_amount += price * q
                    sale_items.append({'product_id': p_id, 'quantity': q, 'price': price})
                    
        if total_amount > 0:
            # Create sale
            cursor = conn.cursor()
            cursor.execute('INSERT INTO sales (customer_id, total_amount) VALUES (?, ?)', (customer_id, total_amount))
            sale_id = cursor.lastrowid
            
            # Insert items and deduct stock
            for item in sale_items:
                cursor.execute('INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?, ?, ?, ?)',
                               (sale_id, item['product_id'], item['quantity'], item['price']))
                cursor.execute('UPDATE products SET quantity = quantity - ? WHERE id = ?', (item['quantity'], item['product_id']))
                
            conn.commit()
            flash('Sale completed successfully!', 'success')
        else:
            flash('Invalid sale (check stock or quantities).', 'error')
            
        return redirect(url_for('sales'))
        
    products_list = conn.execute('SELECT * FROM products WHERE quantity > 0').fetchall()
    customers_list = conn.execute('SELECT * FROM customers').fetchall()
    conn.close()
    return render_template('sales.html', products=products_list, customers=customers_list)

@app.route('/customers', methods=['GET', 'POST'])
def customers():
    if 'user_id' not in session: return redirect(url_for('login'))
    conn = get_db_connection()
    
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            name = request.form['name']
            phone = request.form['phone']
            conn.execute('INSERT INTO customers (name, phone) VALUES (?, ?)', (name, phone))
        elif action == 'edit':
            c_id = request.form['id']
            name = request.form['name']
            phone = request.form['phone']
            conn.execute('UPDATE customers SET name=?, phone=? WHERE id=?', (name, phone, c_id))
        elif action == 'delete':
            c_id = request.form['id']
            conn.execute('DELETE FROM customers WHERE id=?', (c_id,))
        conn.commit()
        return redirect(url_for('customers'))
        
    customers_list = conn.execute('SELECT * FROM customers').fetchall()
    conn.close()
    return render_template('customers.html', customers=customers_list)

@app.route('/suppliers', methods=['GET', 'POST'])
def suppliers():
    if 'user_id' not in session: return redirect(url_for('login'))
    conn = get_db_connection()
    
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            name = request.form['name']
            contact = request.form['contact']
            conn.execute('INSERT INTO suppliers (name, contact) VALUES (?, ?)', (name, contact))
        elif action == 'edit':
            s_id = request.form['id']
            name = request.form['name']
            contact = request.form['contact']
            conn.execute('UPDATE suppliers SET name=?, contact=? WHERE id=?', (name, contact, s_id))
        elif action == 'delete':
            s_id = request.form['id']
            conn.execute('DELETE FROM suppliers WHERE id=?', (s_id,))
        conn.commit()
        return redirect(url_for('suppliers'))
        
    suppliers_list = conn.execute('SELECT * FROM suppliers').fetchall()
    conn.close()
    return render_template('suppliers.html', suppliers=suppliers_list)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
