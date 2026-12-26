"""Exports the trained model to ONNX, so the application does not need TensorFlow.

python -m ml.export second     after the second step, for pictures with 224 pixels
    python -m ml.export third      after the third step, for pictures with 320 pixels
"""

import os

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import keras
import numpy as np
import onnx
import onnxruntime
import pandas as pd

from ml.train import SIZE, make_dataset  # the size belongs to the step

OUTPUT = f"app/ml/artifacts/deepfake_{SIZE}.onnx"


def remove_unused_inputs() -> None:
    """The converter lists two constants as inputs, although nothing uses them."""
    file = onnx.load(OUTPUT)
    del file.graph.input[1:]
    onnx.save(file, OUTPUT)


def main(source: str = "ml/best.keras") -> None:
    model = keras.models.load_model(source)

    # Second output: the last feature map weighted with the weights of the final layer.
    # Its average is the score, so it shows exactly which parts raise or lower the score
    # (class activation map).
    features = model.get_layer("pooled").input
    weights, bias = model.get_layer("score").get_weights()
    layer = keras.layers.Conv2D(1, 1, name="heatmap")
    heatmap = layer(features)
    layer.set_weights([weights[None, None], bias])
    with_map = keras.Model(model.input, [model.output, heatmap])

    # The exported file must give the same result as the Keras model.
    rows = pd.read_csv("ml/images.csv").query("split == 'validation'").head(8)
    batch = next(iter(make_dataset(rows)))[0].numpy()
    expected = with_map.predict(batch, verbose=0)[0]
    with_map.export(OUTPUT, format="onnx", verbose=False)
    remove_unused_inputs()
    session = onnxruntime.InferenceSession(OUTPUT)
    score, maps = session.run(None, {session.get_inputs()[0].name: batch})
    assert np.allclose(score, expected, atol=1e-2)
    assert np.allclose(maps.mean(axis=(1, 2)), score, atol=1e-2)
    print(
        "exported", [i.name for i in session.get_inputs()], [o.name for o in session.get_outputs()]
    )


if __name__ == "__main__":
    main()
