# Optional neural components

The **public default** remains `nspc.phonemize_text` and
`nspc.phonemize_word`: the deterministic rule-based NSPC engine. Neural
models are preserved under `nspc.core.neural_g2p` and
`nspc.core.pure_neural_g2p`; they are not silently mixed into ordinary calls.

## Standalone pure-neural inference

```python
from nspc.neural import load_pure_neural

model = load_pure_neural()
assert model is not None
print(model.phonemize_word("नमस्ते"))
print(model.phonemize_sentence("नमस्ते संसार"))
```

The model uses the provided `nspc/data/pure_neural_g2p_v1.b64` and
`pure_neural_context_v1.b64` assets. The optional context model is loaded on
sentence calls. It requires no third-party ML framework. A bundled Linux C11
`.so` is available when supported; other platforms use the tested pure-Python
fallback. The single-binary speed claims from the upstream experiment must not
be generalized to Windows Python fallback performance.

The trained artifacts are unchanged in this synchronization. No unseen-word
accuracy or replacement of the deterministic engine is asserted. Run root-
separated, unseen, adjudicated evaluation before retraining or promotion.

## Optional rule-prior neural refinement

```python
from nspc.neural import load_rule_neural

refiner = load_rule_neural()
assert refiner is not None
# Available APIs include phonemize_word and refine_rule_phones.
```

`load_rule_neural()` uses the preserved `neural_g2p_v3.b64` ensemble. It is an
explicit alternative to deterministic production behavior, not an automatic
extension of it.

## Data and training boundary

`data/gold/gold.tsv` is the authoritative Gold. `gold_extended.tsv` contains
additional reviewed and explicitly labeled derived rows, not replacements for
Gold. Archived Google/Silver comparisons have known errors and must not become
Gold merely because they match an engine. See the root README and the training
data documentation for provenance.

For layout and licensing, see the repository root `LICENSE`, package metadata,
and model-training sources. Retaining a model never assigns it a new license or
reclassifies third-party speech/pronunciation data as MIT.
