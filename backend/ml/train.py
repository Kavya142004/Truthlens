"""Trains the deepfake classifier. Run ml.export after the second and after the third step.

    python -m ml.train first     5 epochs with the OpenForensics faces
    python -m ml.train second    3 more epochs with all sources
    python -m ml.train third     3 more epochs with larger pictures (320 pixels) and our own edits

EfficientNetV2-B0 (weights from ImageNet) + average pooling + one output. The first blocks
stay frozen, because general edges and textures are already learned. The first two steps take about
70 minutes on 4 CPU cores, the third one about two hours.

Why three steps? The first model was very good on OpenForensics but called 63% of real portraits
fake: all its real faces were small in the picture, so a large face looked wrong. The second
step adds portraits and a random zoom. After it, only 14% of the Photoshop pictures were found: 670 examples
are too few, and at 224 pixels the edges of a small edit are hard to see. The third step adds 3,400 own edits
(ml/make_edits.py) and uses larger pictures. It finds more edits, but it is a little worse for faces in
normal photos. So the app keeps the networks of both steps and takes the average.
"""

import os
import sys

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import keras
import numpy as np
import pandas as pd
import tensorflow as tf
from sklearn.metrics import accuracy_score, roc_auc_score

SIZE = 320 if sys.argv[1:] == ["third"] else 224
BATCH = 32
EPOCHS = {"first": 5, "second": 3, "third": 3}
RATE = {"first": 4e-4, "second": 2e-4, "third": 2e-4}
# Weights file of keras.applications.EfficientNetV2B0. "imagenet" downloads it.
WEIGHTS = os.environ.get("IMAGENET_WEIGHTS", "imagenet")


def load_image(path: str) -> tf.Tensor:
    image = tf.io.decode_image(tf.io.read_file(path), channels=3, expand_animations=False)
    return tf.image.resize(image, (SIZE, SIZE))


def change_a_little(image: tf.Tensor) -> tf.Tensor:
    """Random changes that also happen to real pictures on the internet."""
    image = tf.image.random_flip_left_right(image)
    if tf.random.uniform([]) < 0.6:  # the face can fill more of the picture
        side = tf.random.uniform([], int(SIZE * 0.55), SIZE, dtype=tf.int32)
        image = tf.image.random_crop(image, [side, side, 3])
        image = tf.image.resize(image, (SIZE, SIZE))
    image = tf.image.random_brightness(image, 25)
    image = tf.image.random_contrast(image, 0.85, 1.15)
    image = tf.cast(tf.clip_by_value(image, 0, 255), tf.uint8)
    if tf.random.uniform([]) < 0.5:  # saved again with lower quality
        image = tf.image.random_jpeg_quality(image, 40, 95)
    return tf.cast(image, tf.float32)


def make_dataset(rows: pd.DataFrame, training: bool = False) -> tf.data.Dataset:
    data = tf.data.Dataset.from_tensor_slices((rows["path"].to_numpy(str), rows["fake"].to_numpy()))
    if training:
        data = data.shuffle(len(rows), seed=1)
    data = data.map(lambda path, label: (load_image(path), label), num_parallel_calls=4)
    if training:
        data = data.map(lambda image, label: (change_a_little(image), label), num_parallel_calls=4)
    return data.batch(BATCH).prefetch(2)


def build_model() -> keras.Model:
    backbone = keras.applications.EfficientNetV2B0(
        include_top=False, weights=WEIGHTS, input_shape=(SIZE, SIZE, 3)
    )
    for layer in backbone.layers:
        if layer.name.startswith("block4"):
            break
        layer.trainable = False
    for layer in backbone.layers:
        if isinstance(layer, keras.layers.BatchNormalization):
            layer.trainable = False
    pooled = keras.layers.GlobalAveragePooling2D(name="pooled")(backbone.output)
    pooled = keras.layers.Dropout(0.3)(pooled)
    output = keras.layers.Dense(1, name="score")(pooled)
    return keras.Model(backbone.input, output)


def main() -> None:
    keras.utils.set_random_seed(1)
    step = sys.argv[1]
    images = pd.read_csv("ml/images.csv")
    if step == "first":
        images = images[images["source"] == "openforensics"]
    parts = {name: images[images["split"] == name] for name in ("train", "validation", "test")}
    # The portraits are few, so each one is shown twice per epoch, in the last step three times.
    portraits = parts["train"][parts["train"]["source"] != "openforensics"]
    rows = pd.concat([parts["train"], portraits])
    if step == "third":
        rows = pd.concat([rows, portraits, pd.read_csv("ml/own_edits.csv")])
    train, validation = make_dataset(rows, training=True), make_dataset(parts["validation"])

    model = build_model()
    if step != "first":  # the weights fit to every size of the picture
        model.set_weights(keras.models.load_model("ml/best.keras").get_weights())
    steps = EPOCHS[step] * int(np.ceil(len(rows) / BATCH))
    model.compile(
        keras.optimizers.Adam(keras.optimizers.schedules.CosineDecay(RATE[step], steps)),
        keras.losses.BinaryCrossentropy(from_logits=True),
        metrics=[keras.metrics.AUC(name="auc", from_logits=True)],
    )
    best = keras.callbacks.ModelCheckpoint(
        "ml/best.keras", monitor="val_auc", mode="max", save_best_only=True
    )
    history = model.fit(
        train, validation_data=validation, epochs=EPOCHS[step], callbacks=[best], verbose=2
    )
    model = keras.models.load_model("ml/best.keras")

    score = model.predict(make_dataset(parts["validation"]), verbose=0)[:, 0]
    truth = parts["validation"]["fake"].to_numpy()
    print(
        "validation AUC", roc_auc_score(truth, score), "accuracy", accuracy_score(truth, score > 0)
    )
    pd.DataFrame(history.history).round(4).to_csv(f"ml/history_{step}.csv", index_label="epoch")


if __name__ == "__main__":
    main()
