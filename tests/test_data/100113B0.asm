; ---- 100113B0 ----
?_1992:
    push ecx
    push esi
    mov esi, dword [esp+0CH]
    push edi
    lea ecx, [esp+8H]
    mov eax, dword [esi+8H]
    push eax
    push 0
    push 0
    push ecx
    call ?_2425
    mov edx, dword [esp+18H]
    add esp, 16
    test edx, edx
    je ?_1999
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_1999
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_1999
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edi+eax*4], 29
    jz ?_1993
    pop edi
    mov eax, 4294967294
    pop esi
    pop ecx
    ret
?_1993: mov edi, dword [edx+65H]
    test edi, edi
    jnz ?_1994
    pop edi
    mov eax, 4294967293
    pop esi
    pop ecx
    ret
?_1994: mov ecx, dword [esi+0CH]
    push ecx
    push edi
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_1995
    pop edi
    mov eax, 4294967292
    pop esi
    pop ecx
    ret
?_1995: mov edx, dword [esi+4H]
    lea eax, [esp+10H]
    push edx
    push eax
    push 0
    push 0
    call ?_2425
    mov eax, dword [esp+20H]
    add esp, 16
    test eax, eax
    jnz ?_1996
    pop edi
    mov eax, 4294967290
    pop esi
    pop ecx
    ret
?_1996: mov cl, byte [esi+10H]
    mov edx, dword [esi+0CH]
    push ecx
    push edx
    push edi
    call ?_1900
    add esp, 12
    test eax, eax
    jnz ?_1997
    pop edi
    mov eax, 4294967289
    pop esi
    pop ecx
    ret
?_1997: mov cx, word [esi+11H]
    add word [eax+0AH], cx
    mov eax, dword [esi+13H]
    test eax, eax
    jle ?_1998
    xor ecx, ecx
    push eax
    mov cl, byte [?_5532]
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    mov ecx, dword [esp+14H]
    lea edx, [eax+eax*2]
    xor eax, eax
    mov ax, word [?_5672+edx*4]
    mov edx, dword [ecx+4H]
    push eax
    push edx
    call ?_2579
    fild dword [esi+13H]
    mov eax, dword [esi+0CH]
    fmul dword [?_4925+eax*4]
    call ?_3298
    xor ecx, ecx
    push eax
    mov cl, byte [?_5532]
    xor edx, edx
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    lea ecx, [eax+eax*2]
    xor eax, eax
    mov dx, word [?_5672+ecx*4]
    mov ecx, dword [esp+18H]
    push edx
    mov ax, word [ecx+27H]
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea edx, [eax+eax*8]
    mov eax, dword [?_5634+edx*4]
    push eax
    call ?_2564
    add esp, 24
?_1998: pop edi
    xor eax, eax
    pop esi
    pop ecx
    ret
