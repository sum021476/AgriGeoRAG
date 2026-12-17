"""Optional NVIDIA CUDA detection for embedding and reranking workloads."""
from __future__ import annotations


def torch_device() -> str:
    """Return 'cuda' when a usable CUDA device is available, otherwise 'cpu'."""
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def hardware_status() -> dict:
    """Describe the active compute device without making CUDA a requirement."""
    device = torch_device()
    result = {"device": device, "cuda_available": device == "cuda", "gpu_name": None}
    if device == "cuda":
        try:
            import torch
            result["gpu_name"] = torch.cuda.get_device_name(0)
        except Exception:
            result["gpu_name"] = "NVIDIA CUDA GPU"
    return result
