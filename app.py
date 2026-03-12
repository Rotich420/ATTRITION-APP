from flask import Flask, render_template, request, jsonify
import joblib, json, numpy as np, os

import os

port = int(os.environ.get("PORT", 5000))
app.run(host="0.0.0.0", port=port)

app = Flask(__name__)
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")

model         = joblib.load(os.path.join(MODEL_DIR, "best_model.pkl"))
label_encoders = joblib.load(os.path.join(MODEL_DIR, "label_encoder.pkl"))
with open(os.path.join(MODEL_DIR, "metadata.json")) as f:
    metadata = json.load(f)

print(f"Loaded: {metadata['best_model_name']}")

NUMERIC_COLS  = ["SeniorCitizen","tenure","MonthlyCharges","TotalCharges"]
BINARY_COLS   = ["gender","Partner","Dependents","PhoneService","PaperlessBilling"]
MULTI_COLS    = ["MultipleLines","InternetService","OnlineSecurity","OnlineBackup",
                 "DeviceProtection","TechSupport","StreamingTV","StreamingMovies",
                 "Contract","PaymentMethod"]
FEATURE_COLS  = NUMERIC_COLS + BINARY_COLS + MULTI_COLS
CHURN_CLASSES = metadata["churn_classes"]
CHURN_IDX     = CHURN_CLASSES.index("Yes")

@app.route("/")
def index():
    return render_template("index.html", metadata=metadata)

@app.route("/api/predict", methods=["POST"])
def predict():
    try:
        data = request.get_json(force=True)
        row  = [float(data.get(c, 0)) for c in NUMERIC_COLS]
        for col in BINARY_COLS + MULTI_COLS:
            val = str(data.get(col, ""))
            le  = label_encoders[col]
            if val not in le.classes_:
                return jsonify({"error": f"Invalid value '{val}' for '{col}'"}), 400
            row.append(int(le.transform([val])[0]))
        X          = np.array(row).reshape(1, -1)
        prediction = int(model.predict(X)[0])
        proba      = model.predict_proba(X)[0]
        churn_prob = round(float(proba[CHURN_IDX]) * 100, 1)
        stay_prob  = round(100.0 - churn_prob, 1)
        if churn_prob >= 70:   risk_level, risk_color = "High",   "#ef4444"
        elif churn_prob >= 40: risk_level, risk_color = "Medium", "#f59e0b"
        else:                  risk_level, risk_color = "Low",    "#10b981"
        return jsonify({
            "prediction":        prediction,
            "will_leave":        bool(prediction == CHURN_IDX),
            "leave_probability": churn_prob,
            "stay_probability":  stay_prob,
            "risk_level":        risk_level,
            "risk_color":        risk_color,
            "insights":          generate_insights(data, churn_prob),
            "model_name":        metadata.get("best_model_name", "ML Model"),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400

def generate_insights(data, churn_prob):
    insights = []
    contract = data.get("Contract", "")
    if contract == "Month-to-month":
        insights.append({"type":"warning",  "text":"Month-to-month contracts have the highest churn risk"})
    elif contract == "Two year":
        insights.append({"type":"positive", "text":"Two-year contracts are the strongest retention signal"})
    tenure = float(data.get("tenure", 0))
    if tenure < 6:
        insights.append({"type":"warning",  "text":"Customers in their first 6 months churn at 2x the average rate"})
    elif tenure > 36:
        insights.append({"type":"positive", "text":"Long-tenured customers (3+ years) are significantly more loyal"})
    internet = data.get("InternetService", "")
    if internet == "Fiber optic" and data.get("OnlineSecurity") == "No":
        insights.append({"type":"warning",  "text":"Fiber optic without Online Security is a high-churn combination"})
    monthly = float(data.get("MonthlyCharges", 0))
    if monthly > 80:
        insights.append({"type":"warning",  "text":f"Monthly charge of ${monthly:.0f} is above the high-risk threshold"})
    elif monthly < 40:
        insights.append({"type":"positive", "text":"Lower monthly charges correlate with stronger retention"})
    payment = data.get("PaymentMethod", "")
    if payment == "Electronic check":
        insights.append({"type":"warning",  "text":"Electronic check payers churn at nearly 2x the rate of auto-pay customers"})
    elif "automatic" in payment:
        insights.append({"type":"positive", "text":"Automatic payment methods are linked to lower churn rates"})
    if not insights:
        insights.append({"type":"positive" if churn_prob < 30 else "info",
                         "text":"Customer profile shows strong retention indicators" if churn_prob < 30
                                else "Multiple moderate factors contributing to churn risk"})
    return insights[:4]

@app.route("/api/model-info")
def model_info():
    return jsonify(metadata)

@app.route("/api/batch-analyze", methods=["POST"])
def batch_analyze():
    try:
        np.random.seed(123)
        n, cats = 150, metadata["col_categories"]
        results = {"total":n,"high_risk":0,"medium_risk":0,"low_risk":0,"dept_breakdown":{},"avg_attrition_rate":0}
        contract_risks = {c:[] for c in cats["Contract"]}
        for _ in range(n):
            contract = np.random.choice(cats["Contract"])
            row = []
            for col,lo,hi in [("SeniorCitizen",0,1),("tenure",1,72),("MonthlyCharges",18,119),("TotalCharges",19,8685)]:
                row.append(np.random.randint(lo,hi+1) if col=="SeniorCitizen" else np.random.uniform(lo,hi))
            for col in BINARY_COLS + MULTI_COLS:
                val = contract if col=="Contract" else np.random.choice(cats[col])
                row.append(int(label_encoders[col].transform([val])[0]))
            prob = float(model.predict_proba(np.array(row).reshape(1,-1))[0][CHURN_IDX])*100
            contract_risks[contract].append(prob)
            if prob>=70: results["high_risk"]+=1
            elif prob>=40: results["medium_risk"]+=1
            else: results["low_risk"]+=1
        label_map={"Month-to-month":"Month-to-Month","One year":"One Year","Two year":"Two Year"}
        for c,risks in contract_risks.items():
            if risks: results["dept_breakdown"][label_map.get(c,c)]=round(float(np.mean(risks)),1)
        results["avg_attrition_rate"]=round((results["high_risk"]+results["medium_risk"]*0.5)/n*100,1)
        return jsonify(results)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

if __name__ == "__main__":
    app.run(debug=True, port=5000)