from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3, os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'vaga_urbana.db')
app = Flask(__name__)
app.secret_key = 'vaga-urbana-local-key-change-me'
HOURLY_RATE = 8.00
TOTAL_SPOTS = 30

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

def init_db():
    with db() as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cpf TEXT NOT NULL UNIQUE,
            telefone TEXT,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS veiculos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            placa TEXT NOT NULL UNIQUE,
            modelo TEXT NOT NULL,
            tipo TEXT NOT NULL DEFAULT 'Carro',
            cor TEXT,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(cliente_id) REFERENCES clientes(id)
        );
        CREATE TABLE IF NOT EXISTS estacionamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            veiculo_id INTEGER NOT NULL,
            entrada TEXT NOT NULL,
            saida TEXT,
            minutos INTEGER,
            valor REAL,
            status TEXT NOT NULL DEFAULT 'Estacionado',
            vaga INTEGER,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(veiculo_id) REFERENCES veiculos(id)
        );
        CREATE TABLE IF NOT EXISTS pagamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            estacionamento_id INTEGER NOT NULL UNIQUE,
            cliente_id INTEGER NOT NULL,
            veiculo_id INTEGER NOT NULL,
            placa TEXT NOT NULL,
            valor REAL NOT NULL,
            metodo TEXT,
            status TEXT NOT NULL DEFAULT 'Pendente',
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            pago_em TEXT,
            FOREIGN KEY(estacionamento_id) REFERENCES estacionamentos(id),
            FOREIGN KEY(cliente_id) REFERENCES clientes(id),
            FOREIGN KEY(veiculo_id) REFERENCES veiculos(id)
        );
        ''')
        # Migrate older databases so every type of record has a creation timestamp.
        for table, column in [('veiculos','criado_em'), ('estacionamentos','criado_em'), ('pagamentos','criado_em')]:
            existing = [r['name'] for r in conn.execute(f'PRAGMA table_info({table})')]
            if column not in existing:
                conn.execute(f'ALTER TABLE {table} ADD COLUMN {column} TEXT')
                conn.execute(f"UPDATE {table} SET {column}=CURRENT_TIMESTAMP WHERE {column} IS NULL")
        cols = [r['name'] for r in conn.execute('PRAGMA table_info(estacionamentos)')]
        if 'vaga' not in cols:
            conn.execute('ALTER TABLE estacionamentos ADD COLUMN vaga INTEGER')
        # Assign spots to legacy active parking records that predate the spot map.
        active_rows = conn.execute("SELECT id FROM estacionamentos WHERE status='Estacionado' AND vaga IS NULL ORDER BY entrada").fetchall()
        used = {r['vaga'] for r in conn.execute("SELECT vaga FROM estacionamentos WHERE status='Estacionado' AND vaga IS NOT NULL").fetchall()}
        available = [n for n in range(1, TOTAL_SPOTS+1) if n not in used]
        for row, spot in zip(active_rows, available):
            conn.execute('UPDATE estacionamentos SET vaga=? WHERE id=?', (spot, row['id']))

@app.route('/')
def index():
    with db() as conn:
        ativos = conn.execute('''SELECT e.id, e.entrada, e.criado_em, e.vaga, c.nome, v.placa, v.modelo, v.tipo
          FROM estacionamentos e JOIN veiculos v ON v.id=e.veiculo_id
          JOIN clientes c ON c.id=v.cliente_id WHERE e.status='Estacionado' ORDER BY e.entrada DESC''').fetchall()
        pagamentos = conn.execute('''SELECT p.id,p.placa,p.valor,p.status,p.metodo,p.criado_em,c.nome
          FROM pagamentos p JOIN clientes c ON c.id=p.cliente_id ORDER BY p.id DESC LIMIT 12''').fetchall()
        total = conn.execute("SELECT COUNT(*) n FROM estacionamentos WHERE status='Estacionado'").fetchone()['n']
        pendentes = conn.execute("SELECT COALESCE(SUM(valor),0) total FROM pagamentos WHERE status='Pendente'").fetchone()['total']
        receita = conn.execute("SELECT COALESCE(SUM(valor),0) total FROM pagamentos WHERE status='Pago'").fetchone()['total']
        ocupadas = {r['vaga'] for r in conn.execute("SELECT vaga FROM estacionamentos WHERE status='Estacionado' AND vaga IS NOT NULL").fetchall()}
    vagas = [{'numero': n, 'ocupada': n in ocupadas} for n in range(1, TOTAL_SPOTS+1)]
    livres = TOTAL_SPOTS - total
    return render_template('index.html', ativos=ativos, pagamentos=pagamentos, total=total, pendentes=pendentes, receita=receita, tarifa=HOURLY_RATE, vagas=vagas, livres=livres, capacidade=TOTAL_SPOTS)

@app.route('/registrar', methods=['POST'])
def registrar():
    nome = request.form.get('nome','').strip()
    cpf = request.form.get('cpf','').strip()
    telefone = request.form.get('telefone','').strip()
    placa = request.form.get('placa','').strip().upper().replace(' ','')
    modelo = request.form.get('modelo','').strip()
    tipo = request.form.get('tipo','Carro')
    cor = request.form.get('cor','').strip()
    if not all([nome, cpf, placa, modelo]):
        flash('Preencha nome, CPF, placa e modelo do veículo.', 'error')
        return redirect(url_for('index'))
    try:
        with db() as conn:
            cliente = conn.execute('SELECT id FROM clientes WHERE cpf=?', (cpf,)).fetchone()
            if cliente:
                cliente_id = cliente['id']
                conn.execute('UPDATE clientes SET nome=?,telefone=? WHERE id=?', (nome,telefone,cliente_id))
            else:
                cur = conn.execute('INSERT INTO clientes(nome,cpf,telefone) VALUES(?,?,?)',(nome,cpf,telefone))
                cliente_id = cur.lastrowid
            veiculo = conn.execute('SELECT id,cliente_id FROM veiculos WHERE placa=?',(placa,)).fetchone()
            if veiculo:
                if veiculo['cliente_id'] != cliente_id:
                    flash('Essa placa já está vinculada a outro cadastro.', 'error')
                    return redirect(url_for('index'))
                veiculo_id = veiculo['id']
                conn.execute('UPDATE veiculos SET modelo=?,tipo=?,cor=? WHERE id=?',(modelo,tipo,cor,veiculo_id))
            else:
                cur = conn.execute('INSERT INTO veiculos(cliente_id,placa,modelo,tipo,cor,criado_em) VALUES(?,?,?,?,?,?)',(cliente_id,placa,modelo,tipo,cor,datetime.now().isoformat(timespec='seconds')))
                veiculo_id = cur.lastrowid
            existe = conn.execute("SELECT id FROM estacionamentos WHERE veiculo_id=? AND status='Estacionado'",(veiculo_id,)).fetchone()
            if existe:
                flash('Este veículo já está marcado como estacionado.', 'error')
                return redirect(url_for('index'))
            ocupadas = {r['vaga'] for r in conn.execute("SELECT vaga FROM estacionamentos WHERE status='Estacionado' AND vaga IS NOT NULL").fetchall()}
            vaga_livre = next((n for n in range(1, TOTAL_SPOTS+1) if n not in ocupadas), None)
            if vaga_livre is None:
                flash('Estacionamento lotado: não há vagas disponíveis.', 'error')
                return redirect(url_for('index'))
            conn.execute('INSERT INTO estacionamentos(veiculo_id,entrada,status,vaga,criado_em) VALUES(?,?,?,?,?)',(veiculo_id,datetime.now().isoformat(timespec='minutes'),'Estacionado',vaga_livre,datetime.now().isoformat(timespec='seconds')))
        flash('Entrada registrada e cadastro salvo no banco.', 'success')
    except sqlite3.IntegrityError:
        flash('CPF ou placa já cadastrado. Confira os dados.', 'error')
    return redirect(url_for('index'))

@app.route('/saida/<int:session_id>', methods=['POST'])
def saida(session_id):
    agora = datetime.now()
    with db() as conn:
        row = conn.execute('''SELECT e.*,v.id veiculo_id,v.placa,c.id cliente_id FROM estacionamentos e
          JOIN veiculos v ON v.id=e.veiculo_id JOIN clientes c ON c.id=v.cliente_id WHERE e.id=? AND e.status='Estacionado' ''',(session_id,)).fetchone()
        if not row:
            flash('Registro não encontrado ou já encerrado.', 'error')
            return redirect(url_for('index'))
        entrada = datetime.fromisoformat(row['entrada'])
        minutos = max(1, int((agora-entrada).total_seconds()/60))
        horas = max(1, (minutos+59)//60)
        valor = round(horas*HOURLY_RATE,2)
        saida_txt = agora.isoformat(timespec='minutes')
        conn.execute("UPDATE estacionamentos SET saida=?,minutos=?,valor=?,status='Encerrado' WHERE id=?",(saida_txt,minutos,valor,session_id))
        conn.execute('INSERT INTO pagamentos(estacionamento_id,cliente_id,veiculo_id,placa,valor,status) VALUES(?,?,?,?,?,?)',(session_id,row['cliente_id'],row['veiculo_id'],row['placa'],valor,'Pendente'))
    flash(f'Saída calculada: {horas} hora(s), total R$ {valor:.2f}. Pagamento pendente registrado.', 'success')
    return redirect(url_for('index'))

@app.route('/pagar/<int:payment_id>', methods=['POST'])
def pagar(payment_id):
    metodo = request.form.get('metodo','Dinheiro')
    if metodo not in ['PIX','Cartão','Dinheiro']:
        metodo='Dinheiro'
    with db() as conn:
        row=conn.execute("SELECT id FROM pagamentos WHERE id=? AND status='Pendente'",(payment_id,)).fetchone()
        if not row:
            flash('Pagamento não encontrado ou já confirmado.', 'error')
        else:
            conn.execute("UPDATE pagamentos SET status='Pago',metodo=?,pago_em=? WHERE id=?",(metodo,datetime.now().isoformat(timespec='minutes'),payment_id))
            flash('Pagamento marcado como recebido e salvo no banco.', 'success')
    return redirect(url_for('index'))

@app.route('/historico')
def historico():
    with db() as conn:
        rows=conn.execute('''SELECT p.*,c.nome,c.criado_em AS cliente_criado_em,v.modelo,v.criado_em AS veiculo_criado_em,e.entrada,e.saida,e.minutos,e.criado_em AS estacionamento_criado_em FROM pagamentos p
          JOIN clientes c ON c.id=p.cliente_id JOIN veiculos v ON v.id=p.veiculo_id
          JOIN estacionamentos e ON e.id=p.estacionamento_id ORDER BY p.id DESC''').fetchall()
    return render_template('historico.html', rows=rows)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
