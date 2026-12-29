"""
Test del salvataggio dati. Lavorano in una cartella temporanea: non toccano le gare vere.

Uso:  python -m unittest discover -s generator
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import archivio
from controlla_dati import controlla

PUNTI_A = [{'lat': 45.0, 'lon': 11.0, 'ele': 1}, {'lat': 45.09, 'lon': 11.0, 'ele': 2}]
PUNTI_B = [{'lat': 46.0, 'lon': 12.0, 'ele': 1}, {'lat': 46.09, 'lon': 12.0, 'ele': 2}]
PUNTI_C = [{'lat': 47.0, 'lon': 13.0, 'ele': 1}, {'lat': 47.09, 'lon': 13.0, 'ele': 2}]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        self.vera = archivio.ARCHIVIO_DIR
        archivio.imposta_cartella(self.radice)
        archivio.crea_cartelle()

    def tearDown(self):
        archivio.imposta_cartella(self.vera)
        self.tmp.cleanup()

    def gara(self, slug, **extra):
        archivio.save_race(slug, dict(slug=slug, titolo=slug, data='2026-05-01', **extra))

    def punti(self, slug):
        """Tracciato che il sito mostrerebbe per `slug`."""
        sorgente = (archivio.leggi_gara(slug) or {}).get('gpx_reference') or slug
        return archivio._punti(sorgente)

    def corsa(self, slug, tappe, originale=None):
        for i, t in enumerate(tappe):
            t.setdefault('numero', i + 1)
            t.setdefault('nome', f'Tappa {i + 1}')
            t.setdefault('data', '2026-05-01')
        main = {'titolo': slug, 'data': '2026-05-01', 'categoria': ['Junior'], 'genere': 'Maschile'}
        archivio.save_stage_race(slug, main, tappe, originale=originale)


class Numeri(unittest.TestCase):
    def test_virgola(self):
        self.assertEqual(archivio.parse_numero('123,4'), 123.4)
        self.assertIsNone(archivio.parse_numero(' '))
        for testo in ('12a', 'nan', '-3'):
            with self.assertRaises(ValueError):
                archivio.parse_numero(testo)

    def test_km_scritti_a_mano_e_giri(self):
        p = archivio.PerGiro(1, None, None)
        p.leggi('80', '')
        self.assertEqual(p.totali(2), ('160.0', ''))
        p.leggi('150', '')                  # corretto a mano con 2 giri
        self.assertEqual(p.totali(3)[0], '225.0')

    def test_campo_vuoto_non_viene_azzerato(self):
        self.assertEqual(archivio.PerGiro(1).totali(4), ('', ''))


class Gare(Base):
    def test_rinomina_aggiorna_chi_richiama(self):
        self.gara('a', gpx_points=PUNTI_A)
        self.gara('b', gpx_reference='a')
        archivio.rinomina_gara('a', 'a2')
        self.gara('a2')
        self.assertEqual(self.punti('b'), PUNTI_A)
        self.assertEqual(self.punti('a2'), PUNTI_A)
        self.assertIsNone(archivio.leggi_gara('a'))

    def test_elimina_gara_richiamata(self):
        self.gara('a', gpx_points=PUNTI_A)
        self.gara('b', gpx_reference='a')
        self.gara('c', gpx_reference='a')
        archivio.delete_race('a')
        self.assertEqual(self.punti('b'), PUNTI_A)
        self.assertEqual(self.punti('c'), PUNTI_A)
        self.assertEqual(controlla(self.radice)[0], [])

    def test_slug_occupato(self):
        self.gara('a')
        self.assertTrue(archivio.slug_occupato('a'))
        self.assertIsNone(archivio.slug_occupato('a', originale='a'))
        self.assertIsNone(archivio.slug_occupato('libero'))
        self.assertTrue(archivio.slug_occupato('../x'))

    def test_punto_arrivo(self):
        self.gara('a', gpx_points=PUNTI_A)
        self.gara('b', gpx_reference='a')
        fine = (45.09, 11.0)
        self.assertEqual(archivio.punto_arrivo(slug='a'), fine)          # gara salvata
        self.assertEqual(archivio.punto_arrivo(slug='b'), fine)          # che richiama
        self.assertEqual(archivio.punto_arrivo(PUNTI_B, 'a'), fine)      # vale il richiamo
        self.assertEqual(archivio.punto_arrivo(PUNTI_B), (46.09, 12.0))  # appena caricato
        self.assertIsNone(archivio.punto_arrivo(slug='manca'))

    def test_campi_interni_non_salvati(self):
        self.gara('a', _center_lat=1.0, _center_lon=2.0)
        self.assertNotIn('_center_lat', archivio.leggi_gara('a'))


class Tappe(Base):
    def setUp(self):
        super().setUp()
        self.corsa('giro', [{'slug_tappa': f'giro-S{n}', 'gpx_points': p}
                            for n, p in ((1, PUNTI_A), (2, PUNTI_B), (3, PUNTI_C))])
        self.gara('usa-s1', gpx_reference='giro-S1')
        self.gara('usa-s2', gpx_reference='giro-S2')

    def test_rimozione_con_rinumerazione(self):
        # via la prima: la 2 diventa S1 e la 3 diventa S2
        self.corsa('giro', [
            {'slug_tappa': 'giro-S1', '_slug_originale': 'giro-S2', 'gpx_points': PUNTI_B},
            {'slug_tappa': 'giro-S2', '_slug_originale': 'giro-S3', 'gpx_points': PUNTI_C},
        ], originale='giro')
        self.assertEqual(self.punti('giro-S1'), PUNTI_B)
        self.assertEqual(self.punti('giro-S2'), PUNTI_C)
        self.assertEqual(self.punti('usa-s1'), PUNTI_A)     # era la tappa rimossa
        self.assertEqual(self.punti('usa-s2'), PUNTI_B)     # era quella rinumerata
        self.assertIsNone(archivio.leggi_gara('giro-S3'))
        self.assertEqual(controlla(self.radice)[0], [])

    def test_tappa_che_richiamava_quella_rimossa(self):
        tappe = [{'slug_tappa': 'giro-S1', '_slug_originale': 'giro-S2', 'gpx_reference': 'giro-S1'}]
        self.corsa('giro', tappe, originale='giro')
        self.assertEqual(self.punti('giro-S1'), PUNTI_A)
        self.assertEqual(controlla(self.radice)[0], [])

    def test_nuova_tappa_senza_gpx_non_eredita_quello_vecchio(self):
        self.corsa('giro', [{'slug_tappa': 'giro-S1'}], originale='giro')
        self.assertIsNone(self.punti('giro-S1'))
        self.assertEqual(self.punti('usa-s1'), PUNTI_A)

    def test_elimina_una_sola_tappa(self):
        archivio.elimina_tappa('giro-S2')
        corsa = archivio.leggi_gara('giro')
        self.assertEqual([t['slug'] for t in corsa['tappe']], ['giro-S1', 'giro-S3'])
        self.assertEqual(corsa['n_tappe'], 2)
        self.assertEqual(self.punti('usa-s2'), PUNTI_B)
        self.assertEqual(controlla(self.radice)[0], [])

    def test_elimina_corsa(self):
        corsa = archivio.leggi_gara('giro')
        archivio.delete_stage_race('giro', corsa['tappe'])
        self.assertEqual(self.punti('usa-s1'), PUNTI_A)
        self.assertEqual(controlla(self.radice)[0], [])


class Git(Base):
    def test_push_rifiutato(self):
        def git(dove, *args):
            subprocess.run(['git', '-C', str(dove), *args], check=True, capture_output=True)
        remoto, a, b = (self.radice / n for n in ('r.git', 'a', 'b'))
        git(self.radice, 'init', '-q', '--bare', str(remoto))
        for copia in (a, b):
            git(self.radice, 'clone', '-q', str(remoto), str(copia))
            git(copia, 'config', 'user.email', 't@t')
            git(copia, 'config', 'user.name', 't')
        (a / 'f').write_text('1')
        archivio.imposta_cartella(a)
        self.assertTrue(archivio.git_push_changes()[0])
        (b / 'g').write_text('2')
        archivio.imposta_cartella(b)        # b non ha il commit di a
        riuscito, messaggio = archivio.git_push_changes()
        self.assertFalse(riuscito)
        self.assertIn('git pull', messaggio)

    def test_pubblica_solo_le_gare(self):
        def git(dove, *args):
            return subprocess.run(['git', '-C', str(dove), *args], check=True,
                                  capture_output=True, text=True).stdout
        remoto, a = self.radice / 'r.git', self.radice / 'a'
        git(self.radice, 'init', '-q', '--bare', str(remoto))
        git(self.radice, 'clone', '-q', str(remoto), str(a))
        git(a, 'config', 'user.email', 't@t')
        git(a, 'config', 'user.name', 't')
        archivio.imposta_cartella(a)
        archivio.crea_cartelle()
        self.gara('città', gpx_points=PUNTI_A)
        (a / 'dimenticato.zip').write_text('x')
        (a / 'gia-in-stage.txt').write_text('x')
        git(a, 'add', 'gia-in-stage.txt')
        files = archivio.modifiche_git()
        self.assertEqual(files['dimenticato.zip'], 'nuovo')
        gare = [f for f in files if archivio.solo_gare(f)]
        self.assertTrue(archivio.git_push_changes(files=gare)[0])
        online = git(a, 'ls-tree', '-r', '--name-only', '-z', 'HEAD').split('\0')
        self.assertIn('gare-sorgenti/dettagli/città.json', online)
        self.assertNotIn('dimenticato.zip', online)
        self.assertNotIn('gia-in-stage.txt', online)


class Catalogo(Base):
    def catalogo(self):
        testo = (self.radice / 'public' / 'gare-catalogo.json').read_text(encoding='utf-8')
        return {r['slug']: r for r in json.loads(testo)}

    def test_riga_di_gara_senza_coordinate(self):
        self.gara('a', gpx_points=list(PUNTI_A), luogo='Udine, IT')
        riga = self.catalogo()['a']
        self.assertEqual((riga['tipo'], riga['luogo']), ('gara', 'Udine, IT'))
        self.assertNotIn('partenza', riga)

    def test_tappe_dentro_la_corsa_e_prove_di_campionato(self):
        self.gara('corsa', tipo='corsa_a_tappe',
                  tappe=[{'numero': 1, 'slug': 's1', 'data': '2026-05-01'}])
        self.gara('s1', tipo='tappa', corsa_a_tappe_slug='corsa')
        self.gara('europei', tipo='campionato')
        self.gara('prova', tipo='tappa', corsa_a_tappe_slug='europei', nome_tappa='WJ ITT')
        righe = self.catalogo()
        self.assertEqual(set(righe), {'corsa', 'prova'})
        self.assertEqual(righe['corsa']['tappe'][0]['slug'], 's1')
        self.assertEqual(righe['prova']['nome'], 'europei WJ ITT')


if __name__ == '__main__':
    unittest.main()
