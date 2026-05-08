from flask import Flask, render_template, request, redirect, url_for, flash, session
from datetime import datetime
import sqlite3
import hashlib
import os
import shutil

app = Flask(__name__)
app.secret_key = 'sua-chave-secreta-123456'

DATABASE = 'sos_orcamento.db'

def get_db_connection():
    """Retorna uma conexão com o banco SQLite"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Cria as tabelas automaticamente se não existirem"""
    # Se o banco estiver corrompido, deleta e recria
    if os.path.exists(DATABASE):
        try:
            # Testa se o banco está íntegro
            test_conn = sqlite3.connect(DATABASE)
            test_conn.execute("SELECT 1")
            test_conn.close()
        except sqlite3.DatabaseError:
            print("Banco corrompido detectado. Recriando...")
            os.remove(DATABASE)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Criar tabelas
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS servicos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            descricao TEXT,
            preco_base REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orcamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_cliente TEXT NOT NULL,
            whatsapp TEXT NOT NULL,
            servico_id INTEGER,
            descricao_problema TEXT NOT NULL,
            status TEXT DEFAULT 'pendente',
            valor_estimado REAL,
            data_solicitacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            data_resposta TIMESTAMP,
            observacoes TEXT,
            FOREIGN KEY (servico_id) REFERENCES servicos(id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')
    
    # Inserir serviços padrão se não existirem
    cursor.execute('SELECT COUNT(*) as total FROM servicos')
    total_servicos = cursor.fetchone()['total']
    
    if total_servicos == 0:
        servicos_padrao = [
            ('Formatação e Instalação', 'Formatação completa do sistema, instalação de drivers e softwares essenciais', 150.00),
            ('Remoção de Vírus', 'Limpeza e remoção de malwares, vírus e programas indesejados', 120.00),
            ('Troca de Hardware', 'Substituição de peças e componentes danificados', 80.00),
            ('Manutenção Preventiva', 'Limpeza interna, troca de pasta térmica e otimização', 200.00),
            ('Recuperação de Dados', 'Recuperação de arquivos perdidos ou corrompidos', 250.00),
            ('Instalação de Rede', 'Configuração de rede cabeada e sem fio', 180.00)
        ]
        
        cursor.executemany('''
            INSERT INTO servicos (nome, descricao, preco_base) 
            VALUES (?, ?, ?)
        ''', servicos_padrao)
    
    # Inserir admin padrão (senha: admin123)
    cursor.execute('SELECT COUNT(*) as total FROM admin')
    total_admin = cursor.fetchone()['total']
    
    if total_admin == 0:
        senha_hash = hashlib.sha256('admin123'.encode()).hexdigest()
        cursor.execute('INSERT INTO admin (username, password) VALUES (?, ?)', 
                      ('admin', senha_hash))
    
    conn.commit()
    conn.close()
    print("✅ Banco de dados SQLite inicializado com sucesso!")

# ==================== ROTAS PÚBLICAS ====================
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/servicos')
def pagina_servicos():
    conn = get_db_connection()
    servicos = conn.execute('SELECT * FROM servicos ORDER BY nome').fetchall()
    conn.close()
    return render_template('servicos.html', servicos=servicos)

@app.route('/sobre')
def sobre():
    return render_template('sobre.html')

@app.route('/contato')
def contato():
    return render_template('contato.html')

@app.route('/orcamento')
def orcamento():
    conn = get_db_connection()
    servicos = conn.execute('SELECT * FROM servicos ORDER BY nome').fetchall()
    conn.close()
    return render_template('orcamento.html', servicos=servicos)

@app.route('/enviar_orcamento', methods=['POST'])
def enviar_orcamento():
    nome = request.form['nome']
    whatsapp = request.form['whatsapp']
    servico_id = request.form['servico']
    descricao = request.form['descricao']
    
    if not nome or not whatsapp or not servico_id or not descricao:
        flash('Todos os campos são obrigatórios!', 'error')
        return redirect(url_for('orcamento'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO orcamentos (nome_cliente, whatsapp, servico_id, descricao_problema)
            VALUES (?, ?, ?, ?)
        ''', (nome, whatsapp, servico_id, descricao))
        orc_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        link_acompanhar = url_for('meus_orcamentos', whatsapp=whatsapp, _external=True)
        flash(f'✅ Orçamento #{orc_id} solicitado! Acesse {link_acompanhar} para ver a resposta do administrador.', 'success')
    except Exception as e:
        flash(f'❌ Erro ao enviar orçamento: {str(e)}', 'error')
    
    return redirect(url_for('orcamento'))

# ==================== ACOMPANHAMENTO SEM LOGIN ====================
@app.route('/acompanhar', methods=['GET', 'POST'])
def acompanhar():
    if request.method == 'POST':
        whatsapp = request.form.get('whatsapp')
        if whatsapp:
            return redirect(url_for('meus_orcamentos', whatsapp=whatsapp))
        else:
            flash('Digite seu número de WhatsApp.', 'error')
    return render_template('acompanhar.html')

@app.route('/meus_orcamentos')
def meus_orcamentos():
    whatsapp = request.args.get('whatsapp')
    if not whatsapp:
        flash('Número de WhatsApp não informado.', 'error')
        return redirect(url_for('acompanhar'))
    
    conn = get_db_connection()
    orcamentos = conn.execute('''
        SELECT o.*, s.nome as servico_nome
        FROM orcamentos o
        LEFT JOIN servicos s ON o.servico_id = s.id
        WHERE o.whatsapp = ?
        ORDER BY o.data_solicitacao DESC
    ''', (whatsapp,)).fetchall()
    conn.close()
    
    if not orcamentos:
        flash('Nenhum orçamento encontrado para este WhatsApp.', 'warning')
    
    return render_template('meus_orcamentos.html', orcamentos=orcamentos, whatsapp=whatsapp)

# ==================== ÁREA ADMINISTRATIVA ====================
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = hashlib.sha256(request.form['password'].encode()).hexdigest()
        
        conn = get_db_connection()
        admin = conn.execute('SELECT * FROM admin WHERE username = ? AND password = ?', 
                            (username, password)).fetchone()
        conn.close()
        
        if admin:
            session['admin_logged'] = True
            flash('Login realizado com sucesso!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Usuário ou senha incorretos!', 'error')
    
    return render_template('admin_login.html')

@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin_logged'):
        return redirect(url_for('admin_login'))
    
    conn = get_db_connection()
    orcamentos = conn.execute('''
        SELECT o.*, s.nome as servico_nome, s.preco_base 
        FROM orcamentos o
        LEFT JOIN servicos s ON o.servico_id = s.id
        ORDER BY o.data_solicitacao DESC
    ''').fetchall()
    
    total = conn.execute('SELECT COUNT(*) as total FROM orcamentos').fetchone()['total']
    pendentes = conn.execute('SELECT COUNT(*) as pendentes FROM orcamentos WHERE status = "pendente"').fetchone()['pendentes']
    respondidos = conn.execute('SELECT COUNT(*) as respondidos FROM orcamentos WHERE status != "pendente"').fetchone()['respondidos']
    conn.close()
    
    return render_template('admin_dashboard.html', 
                         orcamentos=orcamentos,
                         total=total,
                         pendentes=pendentes,
                         respondidos=respondidos)

@app.route('/admin/orcamento/<int:id>')
def admin_orcamento_detalhe(id):
    if not session.get('admin_logged'):
        return redirect(url_for('admin_login'))
    
    conn = get_db_connection()
    orcamento = conn.execute('''
        SELECT o.*, s.nome as servico_nome, s.preco_base 
        FROM orcamentos o
        LEFT JOIN servicos s ON o.servico_id = s.id
        WHERE o.id = ?
    ''', (id,)).fetchone()
    conn.close()
    
    if orcamento:
        return render_template('admin_orcamento.html', orcamento=orcamento)
    
    flash('Orçamento não encontrado!', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/responder/<int:id>', methods=['POST'])
def admin_responder(id):
    if not session.get('admin_logged'):
        return redirect(url_for('admin_login'))
    
    valor_estimado = request.form['valor_estimado']
    observacoes = request.form['observacoes']
    status = request.form['status']
    
    conn = get_db_connection()
    conn.execute('''
        UPDATE orcamentos 
        SET valor_estimado = ?, observacoes = ?, status = ?, data_resposta = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (valor_estimado, observacoes, status, id))
    conn.commit()
    conn.close()
    
    flash('✅ Orçamento respondido com sucesso!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged', None)
    flash('Logout realizado com sucesso!', 'success')
    return redirect(url_for('admin_login'))

if __name__ == '__main__':
    # Verifica e recria o banco se necessário
    if os.path.exists(DATABASE):
        try:
            # Testa se o banco está funcionando
            test_conn = sqlite3.connect(DATABASE)
            test_conn.execute("SELECT 1")
            test_conn.close()
            print("Banco de dados existente está íntegro")
        except sqlite3.DatabaseError:
            print("Banco de dados corrompido! Deletando e recriando...")
            os.remove(DATABASE)
            print("Banco antigo removido. Criando novo...")
    
    # Inicializa o banco
    init_db()
    
    print("🚀 Servidor rodando em http://localhost:5000")
    app.run(debug=True)