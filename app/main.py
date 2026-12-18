from fastapi import FastAPI

app = FastAPI(title="Procurement Demo")

@app.get("/")
def root():
    return {"message": "Procurement Demo API is running"}
