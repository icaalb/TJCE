import os
from flask import Flask, render_template_string, request, jsonify
from datetime import datetime, date
import json
from calculate_deadline import calculate_judicial_deadline, load_holidays
from ocr_extractor import analyse_document

app = Flask(__name__)

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "tiff", "bmp"}

# Load holidays data
try:
    holidays = load_holidays()
    comarcas = sorted(list(set([h['scope'] for h in holidays if h['type'] == 'Feriado Municipal'])))
except:
    holidays = []
    comarcas = []


def _allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/')
def index():
    return '''
<!DOCTYPE html>
<html>
<head>
    <title>Calculadora de Prazos Judiciais - TJCE</title>
    <meta charset="UTF-8">
    <style>
        * { box-sizing: border-box; }
        body { font-family: Arial, sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; }
        .header { background: #1e3c72; color: white; padding: 20px; text-align: center; margin-bottom: 20px; border-radius: 6px; }
        .tabs { display: flex; gap: 4px; margin-bottom: 20px; }
        .tab { padding: 10px 20px; background: #dde; border: none; border-radius: 4px 4px 0 0; cursor: pointer; font-size: 15px; }
        .tab.active { background: #1e3c72; color: white; }
        .panel { display: none; }
        .panel.active { display: block; }
        .form-group { margin-bottom: 15px; }
        label { display: block; margin-bottom: 5px; font-weight: bold; }
        input, select { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 4px; }
        button.btn { background: #1e3c72; color: white; padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; font-size: 15px; }
        button.btn:hover { background: #2a52a2; }
        .result { margin-top: 20px; padding: 15px; background: #f8f9fa; border-left: 5px solid #1e3c72; border-radius: 4px; }
        .ocr-result { margin-top: 20px; }
        .ocr-section { background: #f8f9fa; border-left: 5px solid #1e3c72; padding: 12px 16px; margin-bottom: 12px; border-radius: 4px; }
        .ocr-section h3 { margin: 0 0 8px; color: #1e3c72; }
        .badge { display: inline-block; background: #1e3c72; color: white; padding: 2px 8px; border-radius: 12px; margin: 2px; font-size: 13px; }
        .deadline-line { border: 1px solid #ccd; padding: 6px 10px; border-radius: 4px; margin-bottom: 6px; font-size: 13px; }
        pre.raw-text { background: #fff; border: 1px solid #ddd; padding: 10px; max-height: 300px; overflow: auto; font-size: 12px; white-space: pre-wrap; border-radius: 4px; }
        .spinner { display: none; margin-left: 10px; vertical-align: middle; }
        .upload-area { border: 2px dashed #1e3c72; border-radius: 6px; padding: 30px; text-align: center; color: #555; cursor: pointer; }
        .upload-area:hover { background: #f0f4ff; }
    </style>
</head>
<body>
    <div class="header">
        <h1>Calculadora de Prazos Judiciais</h1>
        <p>Tribunal de Justiça do Estado do Ceará</p>
    </div>

    <div class="tabs">
        <button class="tab active" onclick="showTab('calc')">Calcular Prazo</button>
        <button class="tab" onclick="showTab('ocr')">Extrair Dados (OCR)</button>
    </div>

    <!-- PRAZO TAB -->
    <div id="calc" class="panel active">
        <form id="form">
            <div class="form-group">
                <label>Data de Início:</label>
                <input type="date" id="start_date" required>
            </div>
            <div class="form-group">
                <label>Prazo (dias úteis):</label>
                <input type="number" id="num_days" min="1" required>
            </div>
            <div class="form-group">
                <label>Comarca:</label>
                <select id="comarca">
                    <option value="Todas">Todas</option>
                </select>
            </div>
            <button type="submit" class="btn">Calcular Prazo</button>
        </form>
        <div id="result" class="result" style="display:none;"></div>
    </div>

    <!-- OCR TAB -->
    <div id="ocr" class="panel">
        <div class="form-group">
            <label>Envie um PDF ou imagem do processo:</label>
            <div class="upload-area" id="dropZone" onclick="document.getElementById('fileInput').click()">
                <p>&#128196; Clique aqui ou arraste o arquivo (PDF, PNG, JPG, TIFF)</p>
                <input type="file" id="fileInput" accept=".pdf,.png,.jpg,.jpeg,.tiff,.bmp" style="display:none">
                <p id="fileName" style="color:#1e3c72; font-weight:bold;"></p>
            </div>
        </div>
        <button class="btn" onclick="runOCR()">
            Extrair Dados
            <span class="spinner" id="spinner">&#9696;</span>
        </button>
        <div id="ocrResult" class="ocr-result"></div>
    </div>

    <script>
        // Tab switching
        function showTab(id) {
            document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.getElementById(id).classList.add('active');
            event.target.classList.add('active');
        }

        // File selection display
        document.getElementById('fileInput').addEventListener('change', function() {
            document.getElementById('fileName').textContent = this.files[0] ? this.files[0].name : '';
        });

        // Deadline form
        document.getElementById('form').onsubmit = async function(e) {
            e.preventDefault();
            const data = {
                start_date: document.getElementById('start_date').value,
                num_days: document.getElementById('num_days').value,
                comarca: document.getElementById('comarca').value
            };
            try {
                const response = await fetch('/calculate', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(data)
                });
                const result = await response.json();
                const el = document.getElementById('result');
                if (result.success) {
                    el.innerHTML =
                        '<h3>Resultado:</h3>' +
                        '<p><strong>Data de vencimento:</strong> ' + result.deadline_date + ' (' + result.deadline_weekday + ')</p>' +
                        '<p><strong>Prazo:</strong> ' + result.num_days + ' dias úteis</p>' +
                        '<p><strong>Comarca:</strong> ' + result.comarca + '</p>';
                } else {
                    el.innerHTML = '<p style="color:red;">Erro: ' + result.error + '</p>';
                }
                el.style.display = 'block';
            } catch (err) {
                document.getElementById('result').innerHTML = '<p style="color:red;">Erro de conexão</p>';
                document.getElementById('result').style.display = 'block';
            }
        };

        // OCR upload & extraction
        async function runOCR() {
            const file = document.getElementById('fileInput').files[0];
            if (!file) { alert('Selecione um arquivo primeiro.'); return; }
            const formData = new FormData();
            formData.append('file', file);
            document.getElementById('spinner').style.display = 'inline';
            document.getElementById('ocrResult').innerHTML = '';
            try {
                const response = await fetch('/ocr', { method: 'POST', body: formData });
                const result = await response.json();
                document.getElementById('spinner').style.display = 'none';
                if (!result.success) {
                    document.getElementById('ocrResult').innerHTML = '<p style="color:red;">Erro: ' + result.error + '</p>';
                    return;
                }
                renderOCR(result.data);
            } catch (err) {
                document.getElementById('spinner').style.display = 'none';
                document.getElementById('ocrResult').innerHTML = '<p style="color:red;">Erro de conexão</p>';
            }
        }

        function renderOCR(data) {
            let html = '';

            // Process numbers
            html += '<div class="ocr-section"><h3>&#128196; Números de Processo</h3>';
            if (data.process_numbers.length) {
                html += data.process_numbers.map(n => '<span class="badge">' + n + '</span>').join(' ');
            } else {
                html += '<em>Nenhum número de processo encontrado.</em>';
            }
            html += '</div>';

            // Dates
            html += '<div class="ocr-section"><h3>&#128197; Datas Encontradas</h3>';
            if (data.dates.length) {
                html += data.dates.map(d => '<span class="badge">' + d + '</span>').join(' ');
            } else {
                html += '<em>Nenhuma data encontrada.</em>';
            }
            html += '</div>';

            // Deadline lines
            html += '<div class="ocr-section"><h3>&#9201; Linhas com Prazos</h3>';
            if (data.deadline_lines.length) {
                data.deadline_lines.forEach(function(item) {
                    const dates = item.dates.length ? ' <strong>[' + item.dates.join(', ') + ']</strong>' : '';
                    html += '<div class="deadline-line">' + escapeHtml(item.line) + dates + '</div>';
                });
            } else {
                html += '<em>Nenhuma linha de prazo encontrada.</em>';
            }
            html += '</div>';

            // Raw text
            html += '<div class="ocr-section"><h3>&#128220; Texto Extraído (' + data.pages + ' página(s))</h3>';
            html += '<pre class="raw-text">' + escapeHtml(data.full_text) + '</pre></div>';

            document.getElementById('ocrResult').innerHTML = html;
        }

        function escapeHtml(str) {
            return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        }

        // Set today's date
        document.getElementById('start_date').value = new Date().toISOString().split('T')[0];
    </script>
</body>
</html>
    '''


@app.route('/calculate', methods=['POST'])
def calculate():
    try:
        data = request.json
        start_date_str = data.get('start_date')
        num_days = int(data.get('num_days'))
        comarca = data.get('comarca')

        if comarca == 'Todas':
            comarca = None

        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        deadline_str = calculate_judicial_deadline(start_date_str, num_days, comarca)
        deadline_date = datetime.strptime(deadline_str, '%Y-%m-%d').date()

        weekdays = ['Segunda-feira', 'Terça-feira', 'Quarta-feira', 'Quinta-feira', 'Sexta-feira', 'Sábado', 'Domingo']

        return jsonify({
            'success': True,
            'deadline_date': deadline_date.strftime('%d/%m/%Y'),
            'deadline_weekday': weekdays[deadline_date.weekday()],
            'num_days': num_days,
            'comarca': comarca or 'Todas'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/ocr', methods=['POST'])
def ocr():
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'Nenhum arquivo enviado.'})

    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': 'Nome de arquivo vazio.'})

    if not _allowed(file.filename):
        return jsonify({'success': False, 'error': 'Tipo de arquivo não suportado.'})

    save_path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(save_path)

    try:
        result = analyse_document(save_path)
        return jsonify({'success': True, 'data': result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        if os.path.exists(save_path):
            os.remove(save_path)


if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=8080)
