from django.shortcuts import render, get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.csrf import csrf_exempt
import razorpay
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from .models import Payment

razorpay_client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

def index(request):
    return render(request, 'index.html')

@csrf_exempt
@api_view(['POST'])
def create_payment(request):
    amount = request.data.get('amount')
    customer_name = request.data.get('name', '')
    customer_email = request.data.get('email', '')
    customer_contact = request.data.get('contact', '')

    try:
        # Create Razorpay order
        payment_order = razorpay_client.order.create({
            'amount': int(float(amount) * 100),  # Amount in paise
            'currency': 'INR',
            'payment_capture': 1
        })
        
        # Save payment record in database
        payment = Payment.objects.create(
            razorpay_order_id=payment_order['id'],
            amount=float(amount),
            currency='INR',
            status='created',
            customer_name=customer_name,
            customer_email=customer_email,
            customer_contact=customer_contact
        )
        
        return Response({
            'amount': int(float(amount) * 100),
            'currency': 'INR',
            'razorpay_key': settings.RAZORPAY_KEY_ID,
            'razorpay_order_id': payment_order['id']
        }, status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


@csrf_exempt
def verify_payment(request):  
    try:
        # Get form data from Razorpay callback
        razorpay_payment_id = request.POST.get('razorpay_payment_id')
        razorpay_order_id = request.POST.get('razorpay_order_id')
        razorpay_signature = request.POST.get('razorpay_signature')

        params_dict = {
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature
        }
        
        # Verify signature
        razorpay_client.utility.verify_payment_signature(params_dict)
        
        # Update payment record
        payment = Payment.objects.get(razorpay_order_id=razorpay_order_id)
        payment.razorpay_payment_id = razorpay_payment_id
        payment.razorpay_signature = razorpay_signature
        payment.status = 'captured'
        payment.save()
        
        # Return HTML response
        return HttpResponse(f"""
            <h1>✅ Payment Successful!</h1>
            <p>Payment ID: {razorpay_payment_id}</p>
            <p>Order ID: {razorpay_order_id}</p>
            <p>Amount: ₹{payment.amount}</p>
            <br>
            <a href="/">Go Back</a>
        """)
        
    except razorpay.errors.SignatureVerificationError:
        # Update payment as failed
        try:
            payment = Payment.objects.get(razorpay_order_id=razorpay_order_id)
            payment.status = 'failed'
            payment.save()
        except Payment.DoesNotExist:
            pass
            
        return HttpResponse("""
            <h1>❌ Payment Failed!</h1>
            <p>Signature verification failed</p>
            <br>
            <a href="/">Try Again</a>
        """)
    except Payment.DoesNotExist:
        return HttpResponse("<h1>❌ Error!</h1><p>Payment record not found</p>")


@csrf_exempt
@api_view(['POST'])
def initiate_refund(request):
    """
    Initiate a full or partial refund for a payment
    Required params: payment_id, amount (optional for partial refund)
    """
    payment_id = request.data.get('payment_id')  # razorpay_payment_id
    refund_amount = request.data.get('amount')  # Optional, for partial refund
    
    if not payment_id:
        return Response({'error': 'payment_id is required'}, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        # Get payment record
        payment = Payment.objects.get(razorpay_payment_id=payment_id)
        
        if payment.status in ['refunded', 'failed']:
            return Response({
                'error': f'Cannot refund payment with status: {payment.status}'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Prepare refund data
        refund_data = {'payment_id': payment_id}
        
        if refund_amount:
            # Partial refund
            refund_amount_paise = int(float(refund_amount) * 100)
            refund_data['amount'] = refund_amount_paise
        else:
            # Full refund
            refund_amount = payment.amount
        
        # Create refund via Razorpay
        refund = razorpay_client.payment.refund(payment_id, refund_data)
        
        # Update payment record
        payment.refund_amount = float(payment.refund_amount) + float(refund_amount)
        payment.razorpay_refund_id = refund['id']
        
        # Update status based on refund type
        if payment.refund_amount >= payment.amount:
            payment.status = 'refunded'
        else:
            payment.status = 'partial_refund'
        
        payment.save()
        
        return Response({
            'message': 'Refund initiated successfully',
            'refund_id': refund['id'],
            'amount_refunded': float(refund_amount),
            'total_refunded': float(payment.refund_amount),
            'status': payment.status
        }, status=status.HTTP_200_OK)
        
    except Payment.DoesNotExist:
        return Response({'error': 'Payment not found'}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


@csrf_exempt
@api_view(['GET'])
def get_payment_status(request, order_id):
    """
    Get payment status by order_id
    """
    try:
        payment = Payment.objects.get(razorpay_order_id=order_id)
        
        # Optionally fetch latest status from Razorpay
        if payment.razorpay_payment_id:
            try:
                razorpay_payment = razorpay_client.payment.fetch(payment.razorpay_payment_id)
                # Update local status if needed
                if razorpay_payment['status'] == 'refunded' and payment.status != 'refunded':
                    payment.status = 'refunded'
                    payment.save()
            except Exception:
                pass  # Continue with local data if Razorpay fetch fails
        
        return Response({
            'order_id': payment.razorpay_order_id,
            'payment_id': payment.razorpay_payment_id,
            'amount': float(payment.amount),
            'currency': payment.currency,
            'status': payment.status,
            'refund_amount': float(payment.refund_amount),
            'customer_name': payment.customer_name,
            'customer_email': payment.customer_email,
            'created_at': payment.created_at,
            'updated_at': payment.updated_at
        }, status=status.HTTP_200_OK)
        
    except Payment.DoesNotExist:
        return Response({'error': 'Payment not found'}, status=status.HTTP_404_NOT_FOUND)


@csrf_exempt
@api_view(['GET'])
def list_payments(request):
    """
    List all payments with optional filtering
    Query params: status, limit
    """
    payment_status = request.GET.get('status')
    limit = request.GET.get('limit', 50)
    
    try:
        limit = int(limit)
    except ValueError:
        limit = 50
    
    # Filter payments
    payments = Payment.objects.all()
    if payment_status:
        payments = payments.filter(status=payment_status)
    
    payments = payments[:limit]
    
    # Serialize payment data
    payment_list = [{
        'order_id': p.razorpay_order_id,
        'payment_id': p.razorpay_payment_id,
        'amount': float(p.amount),
        'status': p.status,
        'refund_amount': float(p.refund_amount),
        'customer_name': p.customer_name,
        'created_at': p.created_at,
    } for p in payments]
    
    return Response({
        'count': len(payment_list),
        'payments': payment_list
    }, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(['GET'])
def fetch_refund_details(request, refund_id):
    """
    Fetch refund details from Razorpay
    """
    try:
        refund = razorpay_client.refund.fetch(refund_id)
        
        return Response({
            'refund_id': refund['id'],
            'payment_id': refund['payment_id'],
            'amount': refund['amount'] / 100,  # Convert paise to rupees
            'currency': refund['currency'],
            'status': refund['status'],
            'created_at': refund['created_at']
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)