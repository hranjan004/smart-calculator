// Banked resident vectors. Upload and execution never overlap (queue ownership).
// D: signed int16 dot product; X: sum of zero-extended (a XOR b).
module vector_engine #(parameter LANES=8)(
 input clk,reset,start,input [7:0] opcode,
 input write_en,input [7:0] write_addr,input [31:0] write_data,
 output reg busy,done,output reg [31:0] result,cycles);
 localparam ROWS=256/LANES;
 reg [9:0] tick;
 reg [7:0] mode;
 wire [31:0] sums [0:LANES-1];
 genvar l;
 generate for(l=0;l<LANES;l=l+1) begin: bank
  (* ram_style="block" *) reg [31:0] mem [0:ROWS-1];
  reg [31:0] rd,product,value,acc;
  always @(posedge clk) begin
   if(write_en && write_addr%LANES==l) mem[write_addr/LANES]<=write_data;
   rd<=mem[tick%ROWS];
   product<=$signed(rd[15:0])*$signed(rd[31:16]);
   value<={16'd0,rd[15:0]^rd[31:16]};
   if(reset || start) acc<=0;
   else if(busy && tick>=2 && tick<ROWS+2) acc<=acc+(mode=="D"?product:value);
  end
  assign sums[l]=acc;
 end endgenerate
 integer i;
 reg [31:0] reduced;
 always @* begin reduced=0;for(i=0;i<LANES;i=i+1) reduced=reduced+sums[i];end
 always @(posedge clk) begin
  done<=0;
  if(reset) begin busy<=0;tick<=0;cycles<=0;result<=0;mode<=0;end
  else if(start&&!busy) begin busy<=1;tick<=0;cycles<=0;mode<=opcode;end
  else if(busy) begin
   cycles<=cycles+1'b1;tick<=tick+1'b1;
   if(tick==ROWS+2) begin result<=reduced;done<=1;busy<=0;end
  end
 end
endmodule
