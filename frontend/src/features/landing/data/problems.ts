/**
 * The problem each paper takes on, in the one sentence NOVARA stored for it. Papers whose
 * sentence did not pass NOVARA's check against the paper's own text have none, and the page
 * says nothing in its place. `papers.test.ts` checks these against the recordings.
 */
export const PROBLEMS: Readonly<Record<string, string>> = {
  "2610.36795":
    "Existing theoretical analyses of transformers focus mainly on computability, not logical reasoning.",
  "2605.30523":
    "Existing transformer expressivity results lack exact characterizations and are sensitive to modeling choices.",
  "2603.22801":
    "Theoretical foundations underlying transformers' success remain largely unexplored.",
  "2603.19954":
    "Transformers show inconsistent success in AI planning tasks, with limited theory on generalization.",
  "2603.19272":
    "Transformers are nominally feedforward, while DNCs are recurrent memory architectures; their relationship is unclear.",
  "2602.08857":
    "Whether trained Transformers actually implement simple interpretable RASP programs remains open.",
  "2601.03117":
    "Transformers are trained on data that is not biologically plausible, unlike brains' prenatal experience.",
  "2601.01754":
    "Standard transformers cannot recognize context-free languages under standard complexity conjectures.",
  "2509.24024": "Understanding the capabilities of transformers is still meager.",
  "2506.22084":
    "Connections between Transformers and GNNs for representation learning on graphs are unclear",
  "2506.12220":
    "Quadratic complexity of self-attention prevents transformers from scaling to long input sequences.",
  "2505.15270":
    "Diffusion Transformers' scalability is limited by the high cost of hyperparameter tuning at large scales.",
  "2502.11467":
    "Approximating column-symmetric polynomials with transformers is not well understood.",
  "2411.03855":
    "Efficiently adapting pre-trained Mamba-based models to downstream tasks remains unexplored.",
  "2408.04040":
    "Synthesis of reduced-product abstract transformers blows up the search space when applied to product domains.",
  "2404.00672":
    "Existing ViT training acceleration methods lose accuracy and break training consistency.",
  "2403.06925":
    "Understanding the inductive biases of transformers and how they differ from other architectures remains elusive.",
  "2402.15478":
    "Whether Transformers are universal function approximators, especially for smooth functions.",
  "2311.17633": "Understanding Transformers and their variants for natural language processing",
  "2307.05979":
    "Classical RL algorithms face unstable training, credit assignment, interpretability, and partial observability.",
  "2307.00067":
    "Transformers are rapidly changing many healthcare applications, but their adoption has not been surveyed.",
  "2305.18699": "Theoretical aspects of Transformers are not well understood.",
  "2211.13184":
    "Most open-source libraries on scaling Transformers focus on improving training or inference with better parallelization.",
  "2210.05675":
    "Whether transformers generalize from in-context versus weight-stored information in different ways.",
  "2209.07474":
    "Transformers' sample efficiency for video classification in low-labeled or semi-supervised settings is unexplored.",
  "2207.03041":
    "Surveying architecture designs and training tricks for vision transformers across computer vision tasks",
  "2205.07417": "No systematic survey exists on how Transformers handle 3D point cloud analysis.",
  "2202.07125":
    "Transformer schemes for time series modeling have not been systematically reviewed.",
  "2111.05464":
    "Prior conclusions that Transformers are more robust than CNNs may stem from unfair experimental settings.",
  "2105.14424": "The performance of transformers in gaze estimation is still unexplored.",
  "2011.04006":
    "Transformers do not scale well to long sequences due to quadratic self-attention complexity.",
};
