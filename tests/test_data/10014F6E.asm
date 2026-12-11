; ---- 10014F6E ----
?_2317:
    lea eax, [ecx+ecx*2]
    pop edi
    pop esi
    lea eax, [ebp+eax*8]
    pop ebp
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_2318: push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    push esi
    push edi
    mov edi, dword [esp+1CH]
    xor esi, esi
    lea ecx, [ebp+8H]
?_2319: cmp byte [ecx+5H], -1
    jz ?_2320
    movsx eax, byte [ecx+4H]
    cdq
    sub eax, edx
    xor edx, edx
    mov dl, byte [ecx]
    sar eax, 1
    mov ebx, edx
    sub ebx, eax
    cmp dword [esp+18H], ebx
    jl ?_2320
    mov ebx, dword [esp+18H]
    add edx, eax
    cmp ebx, edx
    jg ?_2320
    xor edx, edx
    mov dl, byte [ecx+1H]
    mov ebx, edx
    sub ebx, eax
    cmp edi, ebx
    jl ?_2320
    add edx, eax
    cmp edi, edx
    jle ?_2321
?_2320: inc esi
    add ecx, 24
    cmp esi, 64
    jl ?_2319
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
