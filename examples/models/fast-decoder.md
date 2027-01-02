Kind: decoder
SD15: taesd
SDXL: taesdxl
Chroma: taef1
Anima:
MOSS:

- [x] Fetch (visor downloads what is missing, one download at a time, even while a job runs)
- [ ] Delete (visor deletes it from this server when it is next idle, and keeps this note)

On this server:

## About

The tiny decoder (TAESD): turns a drawing into its picture in a fraction of the time the model's own decoder takes, and a little rougher. Shadows come out darker, colour a little punchier, and fine detail such as hair strands and grain softer, with small artifacts now and then. Fine for drafts and for most stylized work. It needs TAESD's encoder and decoder for each family, `taesd`, `taesdxl` and `taef1`, in the models folder's `vae_approx/`: visor fetches those for SD 1.5 and SDXL. None is published for Chroma in a format visor takes, so Chroma's pictures are decoded by its own decoder.

## Downloads

*(Where each of this decoder's files comes from, for `Fetch`: the address it downloads from and its SHA-256.)*

| Part | File | Download | SHA-256 |
|---|---|---|---|
| SD15 encoder | `taesd_encoder.safetensors` | https://huggingface.co/madebyollin/taesd/resolve/main/taesd_encoder.safetensors | 160d90c61c3a5ce50fe2cbe6404b3429f5763772d61b38523cc37e1525b4e19f |
| SD15 decoder | `taesd_decoder.safetensors` | https://huggingface.co/madebyollin/taesd/resolve/main/taesd_decoder.safetensors | f0fb51dd10d41c26612c070fa0b52ea0215a5ff90792134b4971109dd713c019 |
| SDXL encoder | `taesdxl_encoder.safetensors` | https://huggingface.co/madebyollin/taesdxl/resolve/main/taesdxl_encoder.safetensors | 9f37c0b28f72ec4ca835dc7dbf05255bdf323cde8cf12a304674f106466c98ef |
| SDXL decoder | `taesdxl_decoder.safetensors` | https://huggingface.co/madebyollin/taesdxl/resolve/main/taesdxl_decoder.safetensors | f6013131e7eb412ef20113f1acc2ea7d3e47e53196ca0530fa65d9b61d814b61 |
| Chroma encoder | `taef1_encoder.safetensors` |  |  |
| Chroma decoder | `taef1_decoder.safetensors` |  |  |
