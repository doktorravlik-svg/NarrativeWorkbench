import unittest
from novelforge_runtime.providers import provider_config_fingerprint

class ProviderPinningTests(unittest.TestCase):
    def config(self):
        return {"id":"local","type":"openai_compatible","base_url":"http://127.0.0.1:1234/v1",
                "model":"model-a","api_key":"secret-a","headers":{"Authorization":"secret-a"},
                "connect_timeout":10.0,"read_timeout":180.0,"timeout":600.0,
                "native_parameters":False,"sampling_mode":"profile","sampling_overrides":{},
                "system_prompt_lang":"en","chat_path":"/chat/completions","models_path":"/models",
                "reasoning":False,"limit":{},"capabilities":{}}
    def test_secret_rotation_does_not_change_pin(self):
        a=self.config(); b=self.config(); b["api_key"]="secret-b"; b["headers"]={"Authorization":"secret-b"}
        self.assertEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))
    def test_model_or_endpoint_change_changes_pin(self):
        a=self.config(); b=self.config(); b["model"]="model-b"
        self.assertNotEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))
        c=self.config(); c["base_url"]="http://127.0.0.1:1235/v1"
        self.assertNotEqual(provider_config_fingerprint(a),provider_config_fingerprint(c))
    def test_url_credentials_query_and_fragment_are_excluded(self):
        a=self.config(); b=self.config()
        b["base_url"]="http://user:pass@127.0.0.1:1234/v1?token=other#frag"
        self.assertEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))

if __name__ == "__main__":
    unittest.main()
