const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

// TypeScript interfaces for inventory movement API
export interface InventoryMovementItem {
  product_id: number;
  quantity: number;
  batch_code?: string;
  source_warehouse_id?: number;
  destination_warehouse_id?: number;
  mfg_date?: string; // YYYY-MM-DD format
  exp_date?: string; // YYYY-MM-DD format
}

export interface InventoryMovementRequest {
  order_no: string;
  order_type: 'Primary Order' | 'Secondary Order' | 'Transfer Order' | 'Adjustment';
  movement_type: 'Primary Inwarding' | 'Loadout' | 'Delivery' | 'Internal Transfer' | 'Stock Adjustment';
  primary_order_id?: number;  // Optional: actual primary order ID for reliable status updates
  description?: string;
  items: InventoryMovementItem[];
}

export interface InventoryMovementResultItem {
  product_id: number;
  quantity: number;
  batch_code?: string;
  source_warehouse_id?: number;
  source_updated_stock?: number;
  destination_warehouse_id?: number;
  dest_updated_stock?: number;
}

export interface InventoryMovementResponse {
  isSuccess: boolean;
  data: {
    order_no: string;
    order_type: string;
    movement_type: string;
    processed_items: InventoryMovementResultItem[];
    journal_entries_created: number;
    quantity_details?: string[];  // Array of before/after quantity descriptions
  } | null;
  message: string;
  error_code?: string;
}

class InventoryMovementApiService {
  private getAuthHeaders(): HeadersInit {
    const token = localStorage.getItem('access_token');
    return {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    };
  }

  private async handleResponse(response: Response): Promise<InventoryMovementResponse> {
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({ message: response.statusText }));
      throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
    }
    return response.json();
  }

  /**
   * Process inventory movement for various scenarios
   * @param movementRequest - The movement request data
   * @returns Promise<InventoryMovementResponse>
   */
  async processInventoryMovement(movementRequest: InventoryMovementRequest): Promise<InventoryMovementResponse> {
    try {
      const response = await fetch(
        `${API_BASE_URL}/inventory/movement`,
        {
          method: 'POST',
          headers: this.getAuthHeaders(),
          body: JSON.stringify(movementRequest),
        }
      );

      return await this.handleResponse(response);
    } catch (error) {
      console.error('Error processing inventory movement:', error);
      throw error;
    }
  }

  /**
   * Process Primary Inwarding for a primary order
   * @param orderNo - Primary order number (e.g., "P-012")
   * @param primaryOrderId - Actual primary order ID from database
   * @param warehouseId - Destination warehouse ID
   * @param items - Array of items with product_id, quantity, batch_code, mfg_date, exp_date
   * @returns Promise<InventoryMovementResponse>
   */
  async processPrimaryInwarding(
    orderNo: string,
    primaryOrderId: number,
    warehouseId: number,
    items: Array<{
      product_id: number;
      quantity: number;
      batch_code?: string;
      mfg_date?: string;
      exp_date?: string;
    }>
  ): Promise<InventoryMovementResponse> {
    const movementRequest: InventoryMovementRequest = {
      order_no: orderNo,
      order_type: 'Primary Order',
      movement_type: 'Primary Inwarding',
      primary_order_id: primaryOrderId,  // Include the actual primary order ID
      description: `Primary inwarding for order ${orderNo}`,
      items: items.map(item => ({
        ...item,
        destination_warehouse_id: warehouseId
      }))
    };

    return this.processInventoryMovement(movementRequest);
  }

  /**
   * Process Loadout operation (warehouse to vehicle)
   * @param orderNo - Secondary order number (e.g., "S-045")
   * @param sourceWarehouseId - Source warehouse ID
   * @param items - Array of items with product_id, quantity, batch_code
   * @returns Promise<InventoryMovementResponse>
   */
  async processLoadout(
    orderNo: string,
    sourceWarehouseId: number,
    items: Array<{
      product_id: number;
      quantity: number;
      batch_code?: string;
    }>
  ): Promise<InventoryMovementResponse> {
    const movementRequest: InventoryMovementRequest = {
      order_no: orderNo,
      order_type: 'Secondary Order',
      movement_type: 'Loadout',
      description: `Loadout for order ${orderNo}`,
      items: items.map(item => ({
        ...item,
        source_warehouse_id: sourceWarehouseId
      }))
    };

    return this.processInventoryMovement(movementRequest);
  }

  /**
   * Process Delivery operation (final delivery to customer)
   * @param orderNo - Secondary order number (e.g., "S-045")
   * @param sourceWarehouseId - Source warehouse ID (where goods are currently)
   * @param items - Array of items with product_id, quantity, batch_code
   * @returns Promise<InventoryMovementResponse>
   */
  async processDelivery(
    orderNo: string,
    sourceWarehouseId: number,
    items: Array<{
      product_id: number;
      quantity: number;
      batch_code?: string;
    }>
  ): Promise<InventoryMovementResponse> {
    const movementRequest: InventoryMovementRequest = {
      order_no: orderNo,
      order_type: 'Secondary Order',
      movement_type: 'Delivery',
      description: `Delivery for order ${orderNo}`,
      items: items.map(item => ({
        ...item,
        source_warehouse_id: sourceWarehouseId
      }))
    };

    return this.processInventoryMovement(movementRequest);
  }

  /**
   * Process Internal Transfer between warehouses
   * @param transferOrderNo - Transfer order number (e.g., "T-001")
   * @param sourceWarehouseId - Source warehouse ID
   * @param destinationWarehouseId - Destination warehouse ID
   * @param items - Array of items with product_id, quantity, batch_code
   * @returns Promise<InventoryMovementResponse>
   */
  async processInternalTransfer(
    transferOrderNo: string,
    sourceWarehouseId: number,
    destinationWarehouseId: number,
    items: Array<{
      product_id: number;
      quantity: number;
      batch_code?: string;
    }>
  ): Promise<InventoryMovementResponse> {
    const movementRequest: InventoryMovementRequest = {
      order_no: transferOrderNo,
      order_type: 'Transfer Order',
      movement_type: 'Internal Transfer',
      description: `Internal transfer from WH-${sourceWarehouseId} to WH-${destinationWarehouseId}`,
      items: items.map(item => ({
        ...item,
        source_warehouse_id: sourceWarehouseId,
        destination_warehouse_id: destinationWarehouseId
      }))
    };

    return this.processInventoryMovement(movementRequest);
  }
}

// Export singleton instance
const inventoryMovementApiService = new InventoryMovementApiService();
export default inventoryMovementApiService;