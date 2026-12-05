# Checkpoints

These model files are stored on main with Git LFS. Install Git LFS, then run:

```sh
git lfs install
git lfs pull
```

| Model | Path or environment setting |
| --- | --- |
| BiGRU-CTC 126D | `checkpoints/bigru_ctc_motion_best.pt` (default) |
| DGS How2Sign run_011 | Set `FSBOARD_DGS_SEGMENTER_CHECKPOINT=checkpoints/dgs-run011` |
| Uni-Sign How2Sign pose-only | Set `FSBOARD_UNISIGN_CHECKPOINT=checkpoints/unisign/how2sign_pose_only_slt.pth` |
| OpenFS | Set `FSBOARD_OPENFS_CHECKPOINT` to the desired `checkpoints/openfs/<recognizer>/best_model.pth` |

BiGRU comes from the project Task 3 artifact. DGS run_011 was fine-tuned on How2Sign from the [DGS 2026 segmentation checkpoint](https://github.com/sign-language-processing/segmentation/releases/tag/v2026). See the [upstream notice](dgs-run011/UPSTREAM-LICENSE.txt).

The unchanged Uni-Sign weights are by Zecheng Li, Wengang Zhou, Weichao Zhao, Kepeng Wu, Hezhen Hu and Houqiang Li, [Uni-Sign: Toward Unified Sign Language Understanding at Scale](https://arxiv.org/abs/2501.15187). The [original checkpoint](https://huggingface.co/ZechengLi19/Uni-Sign/blob/main/how2sign_pose_only_slt.pth) is distributed under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).

OpenFS weights are by [AIRC-KETI and the OpenFS authors](https://github.com/JunukCha/OpenFS). See the [non-commercial research and education license](openfs/LICENSE.txt).

The ASL pipeline also requires separate runtimes and pose assets. See the [integration guide](../docs/CONTINUOUS_ASL_PIPELINE_INTEGRATION.md) and [MediaPipe asset guide](../models/README.md).
