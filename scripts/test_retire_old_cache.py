import hashlib
import tempfile
import unittest
from pathlib import Path
from retire_old_cache import plan

class RetireOldCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.site = Path(self.tmp.name)
        (self.site/'.nojekyll').touch()
        (self.site/'image.webp').write_bytes(b'new')
        self.old = hashlib.sha256(b'old').hexdigest()
        self.new = hashlib.sha256(b'new').hexdigest()
        self.origin = 'https://piskor.com.ua'
        self.previous = {'version':1,'origin':self.origin,'revision':'old',
                         'files':{'image.webp':{'sha256':self.old}},
                         'versioned_urls':{'/image.webp?v='+self.old[:12]:'image.webp'}}
        self.current = {'version':1,'origin':self.origin,'revision':'new',
                        'files':{'image.webp':{'sha256':self.new}},
                        'versioned_urls':{'/image.webp?v='+self.new[:12]:'image.webp'}}
    def test_only_obsolete_exact_versions_are_included(self):
        result = plan(self.site,self.current,[self.previous,self.current])
        self.assertEqual(result['obsolete_urls'],1)
        self.assertEqual(result['url_batches'],[[self.origin+'/image.webp?v='+self.old[:12]]])
        self.assertFalse(result['purge_everything'])
    def test_wrong_current_artifact_or_missing_history_fails(self):
        (self.site/'image.webp').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'does not match'):
            plan(self.site,self.current,[self.previous])
        with self.assertRaisesRegex(ValueError,'At least one'):
            plan(self.site,self.current,[])
    def test_different_query_variants_are_not_collapsed(self):
        url='/image.webp?v='+self.old[:12]
        self.previous['versioned_urls'][url+'&width=2']='image.webp'
        result=plan(self.site,self.current,[self.previous])
        self.assertEqual(result['obsolete_urls'],2)
    def test_removed_resource_is_listed_and_batches_have_limit(self):
        (self.site/'image.webp').unlink()
        self.current['files']={}
        for n in range(35): self.previous['versioned_urls']['/image.webp?v='+self.old[:12]+'&n='+str(n)]='image.webp'
        result=plan(self.site,self.current,[self.previous])
        self.assertEqual(result['obsolete_urls'],36)
        self.assertTrue(all(len(batch)<=30 for batch in result['url_batches']))
    def test_unreferenced_previously_public_asset_is_included(self):
        self.previous['versioned_urls'] = {}
        self.previous['files']['image.webp']['urls'] = ['/image.webp']
        result = plan(self.site,self.current,[self.previous])
        self.assertEqual(result['obsolete_urls'],1)
        self.assertEqual(result['url_batches'],[[self.origin+'/image.webp?v='+self.old[:12]]])
    def test_invalid_digest_and_url_are_rejected(self):
        self.previous['versioned_urls']={'//outside.test/image.webp?v='+self.old[:12]:'image.webp'}
        with self.assertRaisesRegex(ValueError,'Invalid versioned URL'):
            plan(self.site,self.current,[self.previous])

if __name__ == '__main__': unittest.main()
