; ---- 10011660 ----
?_2008:
    push ecx
    push esi
    push edi
    mov edi, dword [esp+10H]
    lea ecx, [esp+10H]
    mov eax, dword [edi+8H]
    push eax
    push 0
    push 0
    push ecx
    call ?_2425
    mov edx, dword [esp+20H]
    add esp, 16
    test edx, edx
    je ?_2017
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_2017
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_2017
    xor ecx, ecx
    mov esi, dword [?_5668]
    mov cl, byte [edx]
    add esi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [esi+eax*4], 29
    jz ?_2009
    pop edi
    mov eax, 4294967294
    pop esi
    pop ecx
    ret
?_2009: mov esi, dword [edx+65H]
    test esi, esi
    jnz ?_2010
    pop edi
    mov eax, 4294967293
    pop esi
    pop ecx
    ret
?_2010: mov ecx, dword [edi+4H]
    lea edx, [esp+8H]
    push ecx
    push edx
    push 0
    push 0
    call ?_2425
    mov eax, dword [esp+18H]
    add esp, 16
    test eax, eax
    jnz ?_2011
    pop edi
    mov eax, 4294967290
    pop esi
    pop ecx
    ret
?_2011: mov eax, dword [edi+0CH]
    cmp eax, 3
    jnz ?_2012
    mov eax, dword [esi+14H]
    test eax, eax
    jz ?_2015
    cmp dword [esi+4H], 3
    jl ?_2015
    mov ecx, 1
    pop edi
    mov byte [esi+1BH], cl
    mov byte [esi+1AH], cl
    mov byte [esi+19H], cl
    xor eax, eax
    pop esi
    pop ecx
    ret
?_2012: cmp eax, 2
    jnz ?_2014
    mov eax, dword [esi+10H]
    test eax, eax
    jz ?_2015
    cmp dword [esi+4H], 2
    jl ?_2015
    mov ecx, 1
    mov byte [esi+1AH], cl
?_2013: mov byte [esi+19H], cl
    pop edi
    xor eax, eax
    pop esi
    pop ecx
    ret
?_2014: mov ecx, 1
    cmp eax, ecx
    jnz ?_2016
    mov eax, dword [esi+0CH]
    test eax, eax
    jnz ?_2013
?_2015: pop edi
    mov eax, 4294967289
    pop esi
    pop ecx
    ret
?_2016: pop edi
    mov eax, 4294967288
    pop esi
    pop ecx
    ret
