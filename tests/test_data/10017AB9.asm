; ---- 10017AB9 ----
?_2711:
    xor ecx, ecx
    mov edx, dword [?_5668]
    mov cl, byte [eax]
    add edx, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    lea eax, [edx+eax*4]
    mov al, byte [eax]
    cmp al, 11
    jz ?_2712
    cmp al, 13
    jz ?_2712
    cmp al, 12
    jz ?_2712
    cmp al, 16
    jz ?_2712
    cmp al, 28
    jz ?_2712
    cmp al, 29
    jz ?_2712
    cmp al, 31
    jz ?_2712
    xor eax, eax
    ret
