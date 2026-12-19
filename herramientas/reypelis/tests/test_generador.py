import json, tempfile, unittest
from pathlib import Path
from generar_catalogos import Listing, collect, previous_file, write_catalogs

def fixture(kind, page=1, pages=1):
    root='cartelera-peliculas' if kind=='movie' else 'cartelera-series'
    entry='pelicula' if kind=='movie' else 'serie'
    rows=''.join(f'''<article class="post dfx fcl movies"><header><h2 class="entry-title">Título {page}-{i}</h2><div><span class="vote"><span>TMDB</span> 6.7</span></div></header><div><img src="//image.tmdb.org/t/p/w500/test.jpg"><span class="year">2026</span></div><a class="lnk-blk" href="https://reypelis.net/{entry}/titulo-{page}-{i}/"></a></article>''' for i in range(18))
    nxt=f'<a href="https://reypelis.net/{root}/page/{page+1}/">SIGUIENTE</a>' if page<pages else ''
    return f'{rows}<div class="nav-links"><a class="page-link">{pages}</a>{nxt}</div>'

class ParserTests(unittest.TestCase):
    def test_realistic_cards_movies_and_series(self):
        for kind in ('movie','serie'):
            p=Listing(kind);p.feed(fixture(kind,1,2));p.close()
            self.assertEqual(18,len(p.rows));self.assertEqual(2026,p.rows[0]['anio']);self.assertEqual(6.7,p.rows[0]['puntuacion'])
            self.assertTrue(p.rows[0]['imagen'].startswith('https://image.tmdb.org/'));self.assertEqual(2,p.max_page);self.assertIn('/page/2/',p.next)
    def test_full_and_incremental(self):
        pages={1:fixture('movie',1,2),2:fixture('movie',2,2)}
        def get(url):return pages[2 if '/page/2/' in url else 1]
        obj=collect('movie',full=True,get=get,delay=0);self.assertEqual(36,len(obj['items']))
        updated=collect('movie',previous=obj['items'],get=get,incremental_pages=1,delay=0)
        self.assertEqual(36,len(updated['items']))
    def test_repeated_pages_and_partial_fail(self):
        with self.assertRaises(ValueError):collect('movie',full=True,get=lambda _: fixture('movie',1,2),delay=0)
        broken=fixture('movie',1,2).replace('SIGUIENTE','')
        with self.assertRaises(ValueError):collect('movie',full=True,get=lambda _:broken,delay=0)
    def test_rejects_foreign_urls_and_secrets(self):
        raw=fixture('movie').replace('https://reypelis.net/pelicula/titulo-1-0/','https://example.org/pelicula/a/?token=secret')
        p=Listing('movie');p.feed(raw);self.assertEqual(17,len(p.rows))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);row=Listing('movie');row.feed(fixture('movie'))
            obj={'version':1,'tipo':'movie','items':[{**row.rows[0],'secret':'never-copy'}]}
            (path/'peliculas.json').write_text(json.dumps(obj),encoding='utf8')
            self.assertNotIn('secret',previous_file(path,'movie')[0])
    def test_output_preserved_when_other_category_fails(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out';out.mkdir();(out/'peliculas.json').write_text('anterior')
            def get(url):return fixture('movie') if 'peliculas' in url else '<html></html>'
            with self.assertRaises(ValueError):write_catalogs(out,Path(d)/'prior',get=get,delay=0)
            self.assertEqual('anterior',(out/'peliculas.json').read_text())
if __name__=='__main__':unittest.main()
