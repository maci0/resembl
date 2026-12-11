; ---- 100088F0 ----
?_0869:
    cmp ecx, 8
    jl ?_0870
    mov ecx, dword [eax+8H]
    mov edx, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    mov byte [ecx+edx], bl
    mov edx, dword [eax+14H]
    xor ecx, ecx
    inc edx
    mov cl, byte [eax+16B1H]
    mov dword [eax+14H], edx
    mov word [eax+16B0H], cx
    mov ecx, dword [eax+16B4H]
    add ecx, -8
    mov dword [eax+16B4H], ecx
?_0870: pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
