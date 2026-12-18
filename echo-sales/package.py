from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
with ZipFile('dist/EchoSetup.zip','w',ZIP_DEFLATED) as z:
 z.write('sales.txt','EchoSetup/sales.txt')
 for p in list(Path('mac').glob('*'))+[Path('dist')/n for n in ('app.js','engine.js','index.html')]:
  if p.name=='index.html':
   page=p.read_text()
   if '<!--plus-->' in page:
    page=page.split('<!--plus-->')[0]+page.split('<!--endplus-->')[1]
   page=page.replace('Η διαδικτυακή εκτίμηση ομιλητή συγκρίνει συχνότητα και φασματικά χαρακτηριστικά','Το 3D-Speaker συγκρίνει χαρακτηριστικά φωνής').replace('Η διαδικτυακή έκδοση χρησιμοποιεί κανόνες και ελληνικές λέξεις.','').replace('Η υπηρεσία μεταγραφής του browser μπορεί να λάβει ήχο.','Η μεταγραφή γίνεται τοπικά.')
   page=page.replace('Echo 8','Echo Sales').replace('<div id=setup','<div id=signal role=status style="background:#dff4ef;color:#075c50;padding:12px 16px;border-radius:12px;margin:10px 0;font-weight:600"></div><div id=setup')
   page=page.replace('<div id=signal',Path('seller-panel.html').read_text()+'<div id=signal')
   page=page.replace('Τα χαρακτηριστικά φωνής μένουν προσωρινά στη μνήμη της συσκευής.', 'Με τη «Φωνή μου» η σύγκριση χρησιμοποιεί το αποθηκευμένο προφίλ σου. Δεν αποθηκεύονται δείγματα από τη συζήτηση.').replace('Για δύο φωνές επίλεξε «Αυτόματη εκτίμηση» και ακολούθησε τη ρύθμιση.', 'Η επιλογή «Δύο δείγματα» χρειάζεται προσωρινή ρύθμιση και των δύο φωνών.').replace('Αυτόματη εκτίμηση</option>', 'Δύο δείγματα</option>').replace('Ρύθμιση φωνών</button>', 'Ρύθμιση φωνών</button>')
   z.writestr('EchoSetup/index.html' ,page.replace('<script src="plus.js"></script>',''))
  elif p.is_file():z.write(p,'EchoSetup/'+p.name)
