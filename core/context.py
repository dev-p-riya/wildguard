from .models import FireDetection, RiskPrediction


def site(request):
    demo = (FireDetection.objects.filter(is_demo=True).exists()
            or RiskPrediction.objects.filter(is_demo=True).exists())
    return {"demo_mode": demo}
