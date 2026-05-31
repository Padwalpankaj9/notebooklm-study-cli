# Lecture 1. Machine Learning Foundations

This lecture introduces supervised learning, model fitting, and the idea of
generalization. In supervised learning, we start with labeled examples and try
to learn a mapping from inputs to outputs. A model is useful only if it
performs well on unseen data, not just on the training set.

The workflow has five basic steps. First, define the prediction problem.
Second, collect and clean the data. Third, choose a model family. Fourth, fit
the model by minimizing a loss function. Fifth, evaluate performance on data
the model did not train on.

Gradient descent is a common way to reduce loss. We start with an initial set
of weights, compute the error, and move in the direction that reduces the loss.
The learning rate controls the step size. If the learning rate is too small,
training is slow. If it is too large, the model can bounce around and fail to
converge.

Overfitting happens when the model memorizes noise in the training data instead
of learning stable patterns. Underfitting happens when the model is too simple
to capture the true relationship. The bias-variance tradeoff is a useful mental
model. High bias means the model is too rigid. High variance means the model is
too sensitive to the specific training examples.

To manage this tradeoff, we split data into training, validation, and test
sets. The training set is used to fit the model. The validation set helps tune
hyperparameters. The test set is used once at the end to estimate true
generalization.

Key exam reminder: never use the test set to tune the model. If you use test
results during model selection, the final score becomes optimistic and no
longer reflects unseen performance.
