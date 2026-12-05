"""Kaggle GPU kernel (user 12-05: "görsel kotası bu kadar sınırlı olması sıkıntılı ... kaggle denesen"). Pushed by
src/kaggle_draw.py with the prompts written in place of __PROMPTS__; draws each with FLUX.1-schnell on Kaggle's free T4
and leaves <key>.png + result.json in /kaggle/working for `kaggle kernels output`.

T4 (16 GB, no native bf16): the T5 / CLIP prompt encoding runs once on the CPU in float32 (T5 in fp16 gives NaNs), then
the transformer is loaded 4-bit (bitsandbytes nf4, ~7 GB) with fp16 compute and only the embeddings go to the GPU."""
import gc
import json
import os
import subprocess
import sys
import time
import traceback

os.environ.setdefault("HF_HOME", "/tmp/hf")
PROMPTS = json.loads(r'''__PROMPTS__''')
SIZE = json.loads(r'''__SIZE__''')
OUT = "/kaggle/working"
REPO = "black-forest-labs/FLUX.1-schnell"
RESULT = {"started": time.strftime("%H:%M:%S"), "pictures": {}}


def save() -> None:
    with open(f"{OUT}/result.json", "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=1)


def main() -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers", "accelerate",
                    "bitsandbytes", "sentencepiece", "protobuf"], check=False)
    import torch
    from diffusers import BitsAndBytesConfig, FluxPipeline, FluxTransformer2DModel

    RESULT["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"
    t0 = time.time()
    enc = FluxPipeline.from_pretrained(REPO, transformer=None, vae=None, torch_dtype=torch.float32)
    embeds = {}
    with torch.no_grad():
        for key, prompt in PROMPTS.items():
            pe, pooled, _ = enc.encode_prompt(prompt=prompt, prompt_2=prompt, max_sequence_length=256)
            embeds[key] = (pe.half(), pooled.half())
    del enc
    gc.collect()
    RESULT["encode_s"] = round(time.time() - t0)
    save()

    t0 = time.time()
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)
    transformer = FluxTransformer2DModel.from_pretrained(REPO, subfolder="transformer", quantization_config=quant,
                                                         torch_dtype=torch.float16)
    pipe = FluxPipeline.from_pretrained(REPO, transformer=transformer, text_encoder=None, text_encoder_2=None,
                                        tokenizer=None, tokenizer_2=None, torch_dtype=torch.float16).to("cuda")
    RESULT["load_s"] = round(time.time() - t0)
    save()
    for key, (pe, pooled) in embeds.items():
        t0 = time.time()
        try:
            img = pipe(prompt_embeds=pe.to("cuda"), pooled_prompt_embeds=pooled.to("cuda"), num_inference_steps=4,
                       guidance_scale=0.0, width=SIZE[0], height=SIZE[1],
                       generator=torch.Generator("cuda").manual_seed(7)).images[0]
            lo, hi = img.convert("L").getextrema()
            img.save(f"{OUT}/{key}.png")
            RESULT["pictures"][key] = f"OK {time.time() - t0:.0f}s" + (" (flat: black/blank?)" if hi - lo < 10 else "")
        except Exception as exc:  # noqa: BLE001
            RESULT["pictures"][key] = f"{type(exc).__name__}: {str(exc)[:200]}"
        save()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        RESULT["error"] = traceback.format_exc()[-1500:]
    RESULT["finished"] = time.strftime("%H:%M:%S")
    save()
