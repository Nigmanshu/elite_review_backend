from fastapi import FastAPI, HTTPException, Depends, status, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timedelta
import jwt
import bcrypt
import os
import base64
import uuid
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Elite Review System", version="1.0.0")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB Connection
MONGO_URL = os.getenv( "MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.getenv ("DB_NAME", "elite_reviews")
JWT_SECRET = os.getenv ("JWT_SECRET", "your-secret-key")
ADMIN_PASSWORD_HASH = os.getenv ("ADMIN_PASSWORD_HASH", "$2b$12$lvUt1Pz7Kc2xQ2ELAVXcG.fP14ZgbzY28PGWvLwGMGH6jEzNR2IGu")  # "admin123"

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]
security = HTTPBearer()

# Models
class AdminLogin(BaseModel):
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str

class Review(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    email: str
    rating: int = Field(..., ge=1, le=5)
    comment: str
    subject: Optional[str] = None
    is_featured: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class ReviewCreate(BaseModel):
    name: str
    email: str
    rating: int = Field(..., ge=1, le=5)
    comment: str
    subject: Optional[str] = None

class ReviewUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    rating: Optional[int] = Field(None, ge=1, le=5)
    comment: Optional[str] = None
    subject: Optional[str] = None
    is_featured: Optional[bool] = None

class SiteContent(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    hero_title: str = "Welcome to Elite Reviews"
    hero_subtitle: str = "Share your experience with us"
    hero_image: Optional[str] = None
    about_title: str = "About Us"
    about_content: str = "We value your feedback and strive for excellence."
    contact_email: str = "contact@elitereviews.com"
    contact_phone: str = "+1 (555) 123-4567"
    primary_color: str = "#6366f1"
    secondary_color: str = "#8b5cf6"
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class SiteContentUpdate(BaseModel):
    hero_title: Optional[str] = None
    hero_subtitle: Optional[str] = None
    hero_image: Optional[str] = None
    about_title: Optional[str] = None
    about_content: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    primary_color: Optional[str] = None
    secondary_color: Optional[str] = None

class HeroImage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    image_data: str
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Auth Functions
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=24)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm="HS256")
    return encoded_jwt

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

# Auth Endpoints
@app.post("/api/admin/login", response_model=TokenResponse)
async def admin_login(login_data: AdminLogin):
    if bcrypt.checkpw(login_data.password.encode('utf-8'), ADMIN_PASSWORD_HASH.encode('utf-8')):
        access_token = create_access_token(data={"sub": "admin"})
        return {"access_token": access_token, "token_type": "bearer"}
    raise HTTPException(status_code=401, detail="Invalid credentials")

@app.get("/api/admin/verify")
async def verify_admin(token_data: dict = Depends(verify_token)):
    return {"message": "Token valid", "user": token_data}

# Review Endpoints
@app.post("/api/reviews", response_model=Review)
async def create_review(review_data: ReviewCreate):
    review = Review(**review_data.dict())
    await db.reviews.insert_one(review.dict())
    return review

@app.get("/api/reviews", response_model=List[Review])
async def get_reviews(featured_only: bool = False):
    query = {"is_featured": True} if featured_only else {}
    reviews = await db.reviews.find(query).sort("created_at", -1).to_list(1000)
    return [Review(**review) for review in reviews]

@app.get("/api/reviews/{review_id}", response_model=Review)
async def get_review(review_id: str):
    review = await db.reviews.find_one({"id": review_id})
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    return Review(**review)

@app.put("/api/reviews/{review_id}")
async def update_review(review_id: str, review_data: ReviewUpdate, token_data: dict = Depends(verify_token)):
    update_data = {k: v for k, v in review_data.dict().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()
    
    result = await db.reviews.update_one({"id": review_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Review not found")
    return {"message": "Review updated successfully"}

@app.delete("/api/reviews/{review_id}")
async def delete_review(review_id: str, token_data: dict = Depends(verify_token)):
    result = await db.reviews.delete_one({"id": review_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Review not found")
    return {"message": "Review deleted successfully"}

# Site Content Endpoints
@app.get("/api/site-content", response_model=SiteContent)
async def get_site_content():
    content = await db.site_content.find_one()
    if not content:
        # Create default content
        default_content = SiteContent()
        await db.site_content.insert_one(default_content.dict())
        return default_content
    return SiteContent(**content)

@app.put("/api/site-content")
async def update_site_content(content_data: SiteContentUpdate, token_data: dict = Depends(verify_token)):
    update_data = {k: v for k, v in content_data.dict().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()
    
    await db.site_content.update_one({}, {"$set": update_data}, upsert=True)
    return {"message": "Site content updated successfully"}

# Hero Images Endpoints
@app.post("/api/hero-images")
async def upload_hero_image(title: str, image_data: str, token_data: dict = Depends(verify_token)):
    # Deactivate other images
    await db.hero_images.update_many({}, {"$set": {"is_active": False}})
    
    hero_image = HeroImage(title=title, image_data=image_data)
    await db.hero_images.insert_one(hero_image.dict())
    return {"message": "Hero image uploaded successfully", "id": hero_image.id}

@app.get("/api/hero-images")
async def get_hero_images():
    images = await db.hero_images.find({"is_active": True}).sort("created_at", -1).to_list(10)
    return [HeroImage(**img) for img in images]

# Stats Endpoint
@app.get("/api/stats")
async def get_stats(token_data: dict = Depends(verify_token)):
    total_reviews = await db.reviews.count_documents({})
    featured_reviews = await db.reviews.count_documents({"is_featured": True})
    avg_rating_pipeline = [
        {"$group": {"_id": None, "avg_rating": {"$avg": "$rating"}}}
    ]
    avg_rating_result = await db.reviews.aggregate(avg_rating_pipeline).to_list(1)
    avg_rating = round(avg_rating_result[0]["avg_rating"], 1) if avg_rating_result else 0
    
    return {
        "total_reviews": total_reviews,
        "featured_reviews": featured_reviews,
        "average_rating": avg_rating,
        "total_hero_images": await db.hero_images.count_documents({"is_active": True})
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
