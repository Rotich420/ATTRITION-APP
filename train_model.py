
import os, json
import pandas as pd
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.pipeline import Pipeline

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "data", "WA_Fn-UseC_-Telco-Customer-Churn.csv")
MODEL_DIR = os.path.join(BASE_DIR, "models")

BINARY_COLS  = ["gender","Partner","Dependents","PhoneService","PaperlessBilling"]
MULTI_COLS   = ["MultipleLines","InternetService","OnlineSecurity","OnlineBackup",
                "DeviceProtection","TechSupport","StreamingTV","StreamingMovies",
                "Contract","PaymentMethod"]
NUMERIC_COLS = ["SeniorCitizen","tenure","MonthlyCharges","TotalCharges"]
FEATURE_COLS = NUMERIC_COLS + BINARY_COLS + MULTI_COLS

print("Loading Telco Churn dataset ...")
df = pd.read_csv(DATA_PATH)
df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")
df.dropna(subset=["TotalCharges"], inplace=True)
df.drop(columns=["customerID"], inplace=True)
churn_rate = (df["Churn"] == "Yes").mean()
print(f"  {len(df):,} records  |  churn rate {churn_rate:.1%}")

encoders = {}
for col in BINARY_COLS + MULTI_COLS + ["Churn"]:
    le = LabelEncoder()
    df[col] = le.fit_transform(df[col].astype(str))
    encoders[col] = le

X = df[FEATURE_COLS]
y = df["Churn"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

models = {
    "Random Forest":      RandomForestClassifier(n_estimators=200, max_depth=10, random_state=42, n_jobs=-1),
    "Gradient Boosting":  GradientBoostingClassifier(n_estimators=150, learning_rate=0.1, max_depth=4, random_state=42),
    "Logistic Regression": Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=2000, random_state=42))]),
    "Decision Tree":      DecisionTreeClassifier(max_depth=8, random_state=42),
    "SVM":                Pipeline([("scaler", StandardScaler()), ("clf", SVC(probability=True, kernel="rbf", random_state=42))]),
}

print("\nTraining 5 models ...")
best_model, best_auc, best_name, results = None, 0.0, "", {}
for name, mdl in models.items():
    print(f"  {name} ...", end=" ", flush=True)
    mdl.fit(X_train, y_train)
    acc = accuracy_score(y_test, mdl.predict(X_test))
    auc = roc_auc_score(y_test, mdl.predict_proba(X_test)[:,1])
    results[name] = {"accuracy": round(acc*100,2), "auc_roc": round(auc*100,2)}
    print(f"Accuracy={acc:.3f}, AUC={auc:.3f}")
    if auc > best_auc:
        best_auc, best_model, best_name = auc, mdl, name

print(f"\nBest Model: {best_name} (AUC={best_auc:.3f})")

os.makedirs(MODEL_DIR, exist_ok=True)
joblib.dump(best_model, os.path.join(MODEL_DIR, "best_model.pkl"))
joblib.dump(encoders,   os.path.join(MODEL_DIR, "label_encoder.pkl"))

rf = models["Random Forest"]
fi = dict(zip(FEATURE_COLS, rf.feature_importances_.round(4).tolist()))

metadata = {
    "best_model_name":    best_name,
    "best_auc":           round(best_auc*100, 2),
    "feature_cols":       FEATURE_COLS,
    "churn_classes":      encoders["Churn"].classes_.tolist(),
    "model_results":      results,
    "feature_importance": dict(sorted(fi.items(), key=lambda x: x[1], reverse=True)),
    "col_categories":     {col: encoders[col].classes_.tolist() for col in BINARY_COLS + MULTI_COLS},
    "churn_rate":         round(churn_rate*100, 1),
    "total_records":      len(df),
}
with open(os.path.join(MODEL_DIR, "metadata.json"), "w") as f:
    json.dump(metadata, f, indent=2)

print(f"Model artifacts saved to {MODEL_DIR}/")
print("Training complete!")
