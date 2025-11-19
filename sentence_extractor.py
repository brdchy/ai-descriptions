import os
import re
from bs4 import BeautifulSoup

def extract_sentence_text(filepath=None, mode='file', output_filepath=None, html_raw=None):
    """
    Парсит HTML-приговор, выделяя основной текст между <h1> и <h3>Суд:</h3>.
    Параметры:
      - filepath: путь до HTML-файла (если mode='file')
      - mode: 'file' (читаем файл по filepath) или 'html' (используем строку html_raw)
      - output_filepath: если указан, результат сохраняется туда; иначе возвращается как строка
      - html_raw: строка с html (если mode='html')
    """
    if mode == 'file':
        if filepath is None:
            raise ValueError('Требуется filepath для режима file')
        with open(filepath, encoding='utf-8') as f:
            raw = f.read()
    elif mode == 'html':
        if html_raw is None:
            raise ValueError('Требуется html_raw для режима html')
        raw = html_raw
    else:
        raise ValueError('mode должен быть file или html')

    match = re.search(r'(<h1>.*?</h1>)(.*?)(<h3>Суд:</h3>)', raw, re.DOTALL)
    if not match:
        raise Exception("Не найден основной текст между <h1> и <h3>Суд:</h3>.")
    header = match.group(1)
    main_text = match.group(2)
    def html_to_txt(html):
        soup = BeautifulSoup(html, 'html.parser')
        for br in soup.find_all("br"):
            br.replace_with("\n")
        txt = soup.get_text()
        txt = re.sub(r'\n+', '\n', txt)
        return txt.strip()
    header_txt = html_to_txt(header)
    main_txt = html_to_txt(main_text)
    result = header_txt + '\n\n' + main_txt
    if output_filepath:
        os.makedirs(os.path.dirname(output_filepath), exist_ok=True)
        with open(output_filepath, 'w', encoding='utf-8') as f:
            f.write(result)
        return None
    else:
        return result
