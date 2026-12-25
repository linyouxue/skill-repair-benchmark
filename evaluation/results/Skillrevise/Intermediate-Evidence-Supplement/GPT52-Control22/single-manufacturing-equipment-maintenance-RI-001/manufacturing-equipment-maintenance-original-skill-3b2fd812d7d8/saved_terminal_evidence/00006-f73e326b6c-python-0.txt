from pdfminer.high_level import extract_text
pdf='/app/data/handbook.pdf'
out='/app/data/handbook.txt'
text=extract_text(pdf)
open(out,'w',encoding='utf-8').write(text)
print('wrote',out,'chars',len(text))
lines=text.splitlines()
for i in range(min(80,len(lines))):
    print(f'{i+1:03d}: {lines[i]}')
