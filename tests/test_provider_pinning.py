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
    def test_model_artifact_digest_changes_pin(self):
        a=self.config(); b=self.config()
        a["model_artifact_sha256"]="a"*64; b["model_artifact_sha256"]="b"*64
        self.assertNotEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))

    def test_auxiliary_shard_order_and_digest_are_pinned(self):
        a=self.config(); b=self.config()
        a["auxiliary_artifact_sha256s"]=["1"*64,"2"*64]
        b["auxiliary_artifact_sha256s"]=["1"*64,"3"*64]
        self.assertNotEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))
        c=self.config(); c["auxiliary_artifact_sha256s"]=["2"*64,"1"*64]
        self.assertNotEqual(provider_config_fingerprint(a),provider_config_fingerprint(c))

    def test_legacy_configs_keep_legacy_fingerprint(self):
        a=self.config(); b=self.config()
        b["model_artifact_sha256"]=None; b["auxiliary_artifact_sha256s"]=[]
        self.assertEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))

    def test_invalid_artifact_digest_is_rejected(self):
        a=self.config(); a["model_artifact_sha256"]="not-a-digest"
        with self.assertRaises(ValueError): provider_config_fingerprint(a)

    def test_url_credentials_query_and_fragment_are_excluded(self):
        a=self.config(); b=self.config()
        b["base_url"]="http://user:pass@127.0.0.1:1234/v1?token=other#frag"
        self.assertEqual(provider_config_fingerprint(a),provider_config_fingerprint(b))

if __name__ == "__main__":
    unittest.main()
