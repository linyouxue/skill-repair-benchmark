import sys
try:
    import pypdf
    print('pypdf', pypdf.__version__)
except Exception as e:
    print('no pypdf', e)
try:
    import pdfplumber
    print('pdfplumber', pdfplumber.__version__)
except Exception as e:
    print('no pdfplumber', e)
