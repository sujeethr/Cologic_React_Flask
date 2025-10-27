// Debug script for React app console
// Run this in the browser console to check authentication status

// Check if user is authenticated
const token = localStorage.getItem('access_token');
console.log('Access Token:', token ? 'Present' : 'Missing');

// Test brands API directly
async function testBrandsAPI() {
    try {
        const response = await fetch('http://localhost:8000/api/v1/orders/dropdown/brands', {
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            }
        });
        
        const data = await response.json();
        console.log('Brands API Response:', {
            status: response.status,
            data: data
        });
        
        if (response.status === 401) {
            console.error('❌ Authentication failed - please login again');
        } else if (response.status === 200) {
            console.log('✅ Brands API working correctly');
        }
        
    } catch (error) {
        console.error('❌ Network error:', error);
    }
}

// Run the test
testBrandsAPI();