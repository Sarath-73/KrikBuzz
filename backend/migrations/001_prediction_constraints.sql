ALTER TABLE predictions
    ADD CONSTRAINT ck_prediction_bucket
    CHECK (bucket IN ('0-5', '6-10', '11+'));

ALTER TABLE predictions
    ADD CONSTRAINT ck_prediction_over_positive
    CHECK (over_number >= 1);

ALTER TABLE predictions
    ADD CONSTRAINT ck_prediction_points_positive
    CHECK (points >= 0);

ALTER TABLE prediction_scores
    ADD CONSTRAINT ck_prediction_score_points_positive
    CHECK (points >= 0);
