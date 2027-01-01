---
language:
- multilingual
- af
- am
- ar
- as
- ast
- az
- be
- bg
- bn
- br
- ca
- ceb
- ckb
- co
- cs
- cy
- da
- de
- el
- en
- eo
- es
- et
- eu
- fa
- fi
- fil
- fo
- fr
- fy
- ga
- gd
- gl
- gu
- ha
- haw
- he
- hi
- hmn
- hr
- ht
- hu
- hy
- id
- ig
- ilo
- is
- it
- ja
- jv
- ka
- kk
- km
- kn
- ko
- ku
- ky
- la
- lb
- lo
- lt
- lv
- mg
- mi
- min
- mk
- ml
- mn
- mr
- ms
- mt
- my
- ne
- nl
- 'no'
- ny
- oc
- or
- pa
- pap
- pl
- ps
- pt
- ro
- ru
- rw
- sd
- si
- sk
- sl
- sm
- sn
- so
- sq
- sr
- ss
- st
- su
- sv
- sw
- ta
- te
- tg
- th
- tn
- tr
- tt
- uk
- ur
- uz
- vi
- xh
- yi
- yo
- zh
- zu
library_name: model2vec
license: mit
model_name: shimmer-multilingual
tags:
- embeddings
- static-embeddings
- sparse
- retrieval
- information-retrieval
base_model: minishlab/blink-multilingual-64M
---

<div align="center">
  <img src="figures/shimmer-logo.svg" alt="shimmer logo" width="482">
</div>

shimmer-multilingual is a sparse retrieval model built from the static embeddings of [minishlab/blink-multilingual-64M](https://huggingface.co/minishlab/blink-multilingual-64M), meant to replace BM25 in more than 100 languages. It is the multilingual version of [shimmer](https://huggingface.co/minishlab/shimmer).
Documents are indexed with a tokenizer and a sparse lookup, which runs at hundreds of thousands of documents per second.
Queries are weighted with a per-token constant, which means that querying is encoding-free.
All weights are part of the model's own 250,000-token vocabulary, so they can be stored as impacts in any inverted index, but require no corpus or index to function; a document's representation only depends on the document text, nothing else.

The entire model is 3.0M parameters, and is only 26MB on disk. The whole repo, including the tokenizer and README, is about 34MB.

shimmer-multilingual is a drop-in replacement for BM25. Without using any external corpus statistics, it outperforms BM25 on the majority of benchmarks. This makes it useful in situations where you want good retrieval performance but the corpus distribution changes a lot, or where semantic overlap matters more than exact matches.

## Usage

Install model2vec with the `sparse` extra:

```bash
pip install "model2vec[sparse]>=0.12.1"
```

Load the model with `SparseStaticModel`:

```python
from model2vec.sparse import SparseStaticModel

model = SparseStaticModel.from_pretrained("minishlab/shimmer-multilingual")

documents = model.encode_document(["Example document", "Another document"])
queries = model.encode_query(["Example query"])

scores = queries @ documents.T
```

`encode_document` and `encode_query` return `scipy.sparse` matrices over the 250,000 tokens of the vocabulary.

This model can also be loaded as a [Sentence Transformers](https://github.com/huggingface/sentence-transformers) `SparseEncoder`, which requires `model2vec[sparse]` to be installed:

```python
from sentence_transformers import SparseEncoder

model = SparseEncoder("minishlab/shimmer-multilingual", trust_remote_code=True)

queries = model.encode_query(["Example query"])
documents = model.encode_document(["Example document"])
scores = model.similarity(queries, documents)
```

## Results

![MMTEB(Multilingual, v2.1) retrieval against full MIRACL nDCG@10 for shimmer-multilingual, BM25 and blink-multilingual-64M](figures/mmteb_vs_miracl.png)

All scores are ×100.

- **blink-multilingual-64M** is the dense static model shimmer-multilingual is built from: mean pooling with cosine similarity.
- **BM25** is MTEB's leaderboard baseline (`baseline-bm25s`: k1 1.5, b 0.75, Lucene idf, language-specific stop words and stemmer), run here on every suite.

| Dataset | Metric | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---|---:|---:|---:|
| MIRACL | nDCG@10 | 29.37 | 23.64 | **39.41** |
| NanoMIRACL | nDCG@10 | 65.41 | 52.32 | **66.21** |
| MNanoBEIR | nDCG@10 | 41.18 | 43.92 | **48.05** |
| MMTEB(Multilingual, v2.1) retrieval | nDCG@10 | 48.78 | 44.16 | **51.91** |
| RTEB(beta) | nDCG@10 | 27.62 | 36.80 | **38.63** |

How the suites are built:

- **MIRACL** is the MIRACL dev set with every corpus in full, all 18 languages. MTEB's own MIRACL leaderboard evaluates on reduced corpora, so its scores are not comparable to this row. These scores correct an earlier evaluation error that treated zero-relevance judgments as relevant. The blink rerun also uses MTEB's pinned model revision without truncation.
- **NanoMIRACL** and **MNanoBEIR** come from [HAKARI-Bench](https://github.com/hakari-bench/hakari-bench), which has small ("Nano") versions of retrieval benchmarks. NanoMIRACL is MIRACL reduced to 10,000 documents per language, 18 languages. MNanoBEIR is NanoBEIR in 14 languages (Arabic, German, English, Spanish, French, Italian, Japanese, Korean, Norwegian, Portuguese, Serbian, Swedish, Thai, Vietnamese).
- **MMTEB(Multilingual, v2.1) retrieval** is the retrieval part of the MMTEB leaderboard, 14 tasks scored with each task's main metric. BM25 is its leaderboard entry, and blink-multilingual-64M is evaluated at 256 dimensions. We leave out LEMBPasskeyRetrieval: it is synthetic (find a passkey hidden in filler text), and any model that reads the whole document scores 100 on it, so it measures context length rather than retrieval quality.
- **RTEB** is the main RTEB set.

MTEB's BM25 tokenizer does not handle every script equally well, particularly Hindi, Telugu and Thai. We report the baseline as it is, without changes.

### Per-language and per-task results

<details>
<summary><b>MIRACL</b></summary>

nDCG@10 on the MIRACL dev set, every corpus in full.

| Language | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---:|---:|---:|
| ar | 30.08 | 36.37 | **43.03** |
| bn | 43.44 | 21.01 | **52.23** |
| de | 16.77 | 15.50 | **22.65** |
| en | 19.14 | 24.83 | **35.19** |
| es | 20.92 | 22.08 | **31.05** |
| fa | 23.29 | 26.46 | **33.87** |
| fi | 39.85 | 45.62 | **53.48** |
| fr | 15.23 | 12.50 | **18.59** |
| hi | 26.69 | 12.14 | **36.87** |
| id | 29.81 | 32.60 | **41.62** |
| ja | 25.73 | 19.04 | **35.81** |
| ko | 32.62 | 21.95 | **46.09** |
| ru | 18.89 | 21.58 | **34.55** |
| sw | 43.43 | 40.71 | **50.34** |
| te | 37.23 | 9.14 | **44.97** |
| th | 35.24 | 0.18 | **46.82** |
| yo | 45.63 | 50.31 | **56.60** |
| zh | 24.72 | 13.55 | **25.55** |
| **Mean** | 29.37 | 23.64 | **39.41** |

Recall@100:

| Language | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---:|---:|---:|
| ar | 73.53 | 78.10 | **84.76** |
| bn | 88.09 | 52.60 | **90.79** |
| de | 55.73 | 50.33 | **61.01** |
| en | 59.93 | 69.61 | **79.61** |
| es | 57.37 | 58.65 | **71.27** |
| fa | 66.90 | 67.53 | **74.37** |
| fi | 81.12 | 84.58 | **89.20** |
| fr | 55.64 | 44.86 | **61.76** |
| hi | 71.21 | 34.14 | **76.97** |
| id | 75.40 | 79.28 | **86.95** |
| ja | 71.34 | 54.00 | **82.87** |
| ko | 77.80 | 52.66 | **84.05** |
| ru | 57.10 | 54.27 | **72.48** |
| sw | **85.04** | 78.90 | 85.02 |
| te | 81.10 | 33.23 | **85.47** |
| th | 79.71 | 1.77 | **84.95** |
| yo | 84.59 | 85.50 | **90.48** |
| zh | **71.43** | 53.08 | 67.55 |
| **Mean** | 71.84 | 57.39 | **79.42** |

</details>

<details>
<summary><b>MMTEB(Multilingual, v2.1) retrieval</b></summary>

The main score of each task: nDCG@10, except StatcanDialogueDatasetRetrieval (recall@10). LEMBPasskeyRetrieval is left out (see above).

| Task | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---:|---:|---:|
| StackOverflowQA | 57.33 | **70.26** | 50.17 |
| TwitterHjerneRetrieval | **37.76** | 25.96 | 34.96 |
| AILAStatutes | 15.68 | **21.62** | 15.19 |
| ArguAna | 44.81 | **49.28** | 34.49 |
| HagridRetrieval | 97.73 | 97.62 | **98.19** |
| LegalBenchCorporateLobbying | 86.73 | **90.95** | 88.10 |
| SCIDOCS | 13.15 | **15.78** | 14.19 |
| TRECCOVID | 52.93 | 62.31 | **67.32** |
| BelebeleRetrieval | 53.42 | 37.56 | **55.41** |
| MLQARetrieval | **55.83** | 21.07 | 42.86 |
| StatcanDialogueDatasetRetrieval | 3.65 | 6.05 | **16.53** |
| WikipediaRetrievalMultilingual | 76.05 | 78.07 | **85.33** |
| CovidRetrieval | 55.42 | 15.25 | **83.28** |
| MIRACLRetrievalHardNegatives | 32.43 | 26.51 | **40.78** |
| **Mean** | 48.78 | 44.16 | **51.91** |

</details>

<details>
<summary><b>NanoMIRACL</b></summary>

nDCG@10.

| Language | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---:|---:|---:|
| ar | **66.40** | 63.72 | 63.87 |
| bn | **66.39** | 43.55 | 65.91 |
| de | **65.93** | 53.43 | 62.80 |
| en | 67.32 | 67.54 | **69.14** |
| es | 69.20 | 67.96 | **71.82** |
| fa | 57.63 | 57.72 | **59.23** |
| fi | 78.03 | 77.24 | **81.86** |
| fr | **59.93** | 46.53 | 53.84 |
| hi | 53.96 | 29.09 | **56.24** |
| id | 68.77 | 68.25 | **74.37** |
| ja | 67.53 | 57.59 | **69.61** |
| ko | 61.29 | 45.41 | **65.04** |
| ru | 63.67 | 58.91 | **66.76** |
| sw | **68.79** | 59.21 | 68.11 |
| te | 78.47 | 34.40 | **78.66** |
| th | **64.30** | 2.91 | 64.21 |
| yo | 57.95 | 58.05 | **64.51** |
| zh | **61.84** | 50.26 | 55.80 |
| **Mean** | 65.41 | 52.32 | **66.21** |

</details>

<details>
<summary><b>MNanoBEIR</b></summary>

nDCG@10, mean over the 13 NanoBEIR tasks per language.

| Language | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---:|---:|---:|
| ar | 37.90 | **44.54** | 42.25 |
| de | 42.49 | 45.09 | **48.45** |
| en | 47.58 | **57.32** | 56.29 |
| es | 43.39 | **50.69** | 49.68 |
| fr | 42.67 | **51.45** | 49.94 |
| it | 43.57 | **50.73** | 49.98 |
| ja | 42.72 | 35.13 | **48.67** |
| ko | 40.28 | 35.16 | **46.85** |
| no | 38.27 | 45.67 | **47.07** |
| pt | 42.93 | **50.97** | 50.76 |
| sr | 37.86 | **46.30** | 45.69 |
| sv | 40.29 | 46.15 | **47.70** |
| th | 35.45 | 7.07 | **41.27** |
| vi | 41.08 | **48.65** | 48.16 |
| **Mean** | 41.18 | 43.92 | **48.05** |

</details>

<details>
<summary><b>RTEB</b></summary>

nDCG@10 on the 15 public tasks of RTEB(beta).

| Task | blink-multilingual-64M | BM25 | shimmer-multilingual |
|---|---:|---:|---:|
| LegalQuAD | 36.61 | **76.18** | 67.54 |
| AILACasedocs | 24.85 | 27.84 | **31.60** |
| AILAStatutes | 15.68 | **21.62** | 15.18 |
| LegalSummarization | 56.32 | **60.98** | 55.45 |
| FinanceBench | 33.45 | 46.68 | **58.56** |
| HC3Finance | 23.72 | **28.98** | 24.31 |
| FinQA | 45.48 | **73.87** | 72.81 |
| Apps | 4.11 | **4.76** | 2.76 |
| DS1000 | 23.27 | **41.45** | 31.71 |
| HumanEval | 43.42 | 38.47 | **46.31** |
| MBPP | 39.85 | 11.64 | **55.99** |
| WikiSQL | 23.45 | **52.16** | 51.53 |
| FreshStack | 18.59 | **27.89** | 25.81 |
| SWEbenchCode | 3.72 | **7.76** | 5.96 |
| ChatDoctor | 21.73 | 31.77 | **33.90** |
| **Mean** | 27.62 | 36.80 | **38.63** |

</details>

## Library Authors

Model2Vec was developed by the [Minish Lab](https://github.com/MinishLab) team consisting of [Stephan Tulkens](https://github.com/stephantul) and [Thomas van Dongen](https://github.com/Pringled).

## Citation

Please cite the [Model2Vec repository](https://github.com/MinishLab/model2vec) if you use this model in your work.

```bibtex
@software{minishlab2024model2vec,
  author       = {Stephan Tulkens and {van Dongen}, Thomas},
  title        = {Model2Vec: Fast State-of-the-Art Static Embeddings},
  year         = {2024},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.17270888},
  url          = {https://github.com/MinishLab/model2vec},
  license      = {MIT}
}
```
