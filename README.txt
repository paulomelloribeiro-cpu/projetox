VAGA URBANA - PYTHON + SQLITE (COM VAGAS E TIMESTAMPS)\n
Cada registro agora guarda a data e hora em que foi criado:
- Cliente: criado_em
- Veiculo: criado_em
- Entrada/estacionamento: criado_em, além de entrada e saída
- Pagamento: criado_em, além de pago_em quando confirmado

O banco SQLite (vaga_urbana.db) é criado automaticamente na primeira execução.
Para bancos antigos, o aplicativo adiciona as colunas de timestamp e preenche registros existentes.

INSTALAR E EXECUTAR
1. Extraia o ZIP e abra a pasta VagaUrbana no VS Code.
2. No terminal:
   python -m pip install -r requirements.txt
3. Execute:
   python app.py
4. Abra http://127.0.0.1:5000 no navegador.

NOTA: Horários criados pelo SQLite são armazenados no formato de timestamp padrão (UTC).
Horários de entrada, saída e pagamento usam o horário local do computador.
