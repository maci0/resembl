; ---- 100111B0 ----
?_1981:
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
    je ?_1991
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_1991
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_1991
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edi+eax*4], 29
    jz ?_1982
    pop edi
    mov eax, 4294967294
    pop esi
    pop ecx
    ret
?_1982: mov edx, dword [edx+65H]
    test edx, edx
    jnz ?_1983
    pop edi
    mov eax, 4294967293
    pop esi
    pop ecx
    ret
?_1983: mov ecx, dword [esi+0CH]
    push ecx
    push edx
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_1984
    pop edi
    mov eax, 4294967292
    pop esi
    pop ecx
    ret
?_1984: mov edx, dword [esi+4H]
    lea eax, [esp+10H]
    push edx
    push eax
    push 0
    push 0
    call ?_2425
    mov ecx, dword [esp+20H]
    add esp, 16
    test ecx, ecx
    jnz ?_1985
    pop edi
    mov eax, 4294967290
    pop esi
    pop ecx
    ret
?_1985: mov eax, dword [esi+0CH]
    test eax, eax
    jl ?_1990
    cmp eax, 3
    jg ?_1990
    mov edx, dword [esp+8H]
    push eax
    push ?_1914
    push 0
    push edx
    push ecx
    call ?_1915
    add esp, 20
    test eax, eax
    jnz ?_1986
    pop edi
    mov eax, 4294967289
    pop esi
    pop ecx
    ret
?_1986: mov ecx, dword [esp+10H]
    mov edx, dword [ecx+4H]
    mov dword [eax+4H], edx
    mov ecx, dword [esp+10H]
    mov dx, word [ecx+50H]
    mov word [eax+8H], dx
    mov cx, word [esi+11H]
    add cx, word [?_5628]
    mov byte [eax+0CH], -1
    mov word [eax+0AH], cx
    mov edx, dword [esi+0CH]
    xor ecx, ecx
    mov edi, dword [?_4926+edx*4]
    test edi, edi
    jle ?_1988
    xor edx, edx
?_1987: mov edi, dword [eax+10H]
    inc ecx
    mov dword [edi+edx], -1
    mov edi, dword [esi+0CH]
    add edx, 68
    cmp ecx, dword [?_4926+edi*4]
    jl ?_1987
?_1988: mov eax, dword [esi+13H]
    test eax, eax
    jle ?_1989
    xor ecx, ecx
    push eax
    mov cl, byte [?_5532]
    mov edx, dword [esp+14H]
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    xor ecx, ecx
    lea eax, [eax+eax*2]
    mov cx, word [?_5672+eax*4]
    mov eax, dword [edx+4H]
    push ecx
    push eax
    call ?_2579
    fild dword [esi+13H]
    mov ecx, dword [esi+0CH]
    fmul dword [?_4925+ecx*4]
    call ?_3298
    xor ecx, ecx
    push eax
    mov cl, byte [?_5532]
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    mov ecx, dword [esp+18H]
    lea edx, [eax+eax*2]
    xor eax, eax
    mov ax, word [?_5672+edx*4]
    push eax
    xor eax, eax
    mov ax, word [ecx+27H]
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea edx, [eax+eax*8]
    mov eax, dword [?_5634+edx*4]
    push eax
    call ?_2564
    add esp, 24
?_1989: pop edi
    xor eax, eax
    pop esi
    pop ecx
    ret
?_1990: pop edi
    mov eax, 4294967291
    pop esi
    pop ecx
    ret
