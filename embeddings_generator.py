from sentence_transformers import SentenceTransformer
import torch

MODEL_NAME = "nomic-ai/nomic-embed-text-v1.5"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# Optional: if using v1.5 you can choose a target dimensionality by slicing / asking the model API.
# When using HF-backed SentenceTransformer, the model returns its default dim (usually 768).

model = SentenceTransformer(MODEL_NAME, device=DEVICE, trust_remote_code=True)

def embed_texts(texts):
    """Return embeddings for list of texts (prefix required for doc search)."""
    prefixed_texts = [f"search_document: {t}" for t in texts]
    embs = model.encode(prefixed_texts, batch_size=8, show_progress_bar=False)
    return embs
