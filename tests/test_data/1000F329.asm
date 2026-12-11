; ---- 1000F329 ----
?_1728:
    xor ecx, ecx
    push 1
    mov cl, byte [edi+3H]
    add edi, 24
    mov eax, ecx
    push ?_5317
    shl eax, 4
    add eax, ecx
    push 16603
    shl eax, 8
    add eax, ecx
    push ?_5260
    shl eax, 4
    add eax, ecx
    lea ecx, [esi+1CH]
    lea edx, [eax+eax*8]
    mov eax, dword [esi+2H]
    mov dword [?_5768+edx*4], eax
    mov byte [esi+12H], 64
    mov edx, dword [edi]
    mov dword [ecx], edx
    mov ax, word [edi+4H]
    mov word [ecx+4H], ax
    mov dl, byte [edi+6H]
    mov byte [ecx+6H], dl
    mov byte [esi+22H], 0
    call ?_0267
    mov eax, dword [esp+20H]
    add esp, 16
    test eax, eax
    jz ?_1729
    mov byte [eax], 1
    mov byte [eax+1H], 3
    mov dword [eax+6H], esi
?_1729: pop edi
    xor eax, eax
    pop esi
    ret
    nop
    nop
    nop
    nop
