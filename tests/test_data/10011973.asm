; ---- 10011973 ----
?_2030:
    mov edx, dword [ebp+4H]
    lea eax, [esp+0CH]
    push edx
    push 0
    push 0
    push eax
    call ?_2425
    mov edx, dword [esp+1CH]
    add esp, 16
    test edx, edx
    je ?_2042
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_2042
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    lea eax, [?_5632+ecx*4]
    mov ecx, dword [?_5547]
    cmp eax, ecx
    je ?_2042
    xor ecx, ecx
    mov esi, dword [?_5668]
    mov cl, byte [edx]
    add esi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [esi+eax*4], 29
    jz ?_2031
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    add esp, 20
    ret
?_2031: mov esi, dword [edx+65H]
    test esi, esi
    jnz ?_2032
    pop esi
    pop ebp
    mov eax, 4294967293
    pop ebx
    add esp, 20
    ret
?_2032: mov ecx, dword [ebp+8H]
    push ecx
    push esi
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_2033
    pop esi
    pop ebp
    mov eax, 4294967292
    pop ebx
    add esp, 20
    ret
?_2033: mov dl, byte [ebp+0CH]
    mov eax, dword [ebp+8H]
    push edx
    push eax
    push esi
    call ?_1900
    mov esi, eax
    add esp, 12
    test esi, esi
    mov dword [esp+18H], esi
    jz ?_2034
    mov eax, dword [esp+24H]
    mov cx, word [esi+8H]
    cmp cx, word [eax+50H]
    jnz ?_2034
    mov edx, dword [ebp+8H]
    mov ebx, dword [esi+10H]
    mov ecx, dword [?_4926+edx*4]
    mov edx, dword [ebp+0DH]
    mov dword [esp+10H], ecx
    mov ecx, dword [esp+0CH]
    push edx
    push ?_1914
    push 0
    push ecx
    push eax
    call ?_1915
    add esp, 20
    mov dword [esp+1CH], eax
    test eax, eax
    jnz ?_2035
?_2034: pop esi
    pop ebp
    mov eax, 4294967289
    pop ebx
    add esp, 20
    ret
?_2035: mov ecx, dword [ebp+0DH]
    mov edx, dword [eax+10H]
    push edi
    mov ecx, dword [?_4926+ecx*4]
    mov edi, ecx
    shl edi, 4
    add edi, ecx
    lea ecx, [edx+edi*4]
    mov dword [esp+18H], ecx
    mov ecx, dword [esp+14H]
    mov edi, ecx
    shl edi, 4
    add edi, ecx
    lea ecx, [ebx+edi*4]
    mov edi, dword [esp+18H]
    cmp edx, edi
    mov dword [esp+14H], ecx
    jnc ?_2040
?_2036: cmp dword [edx], -1
    jnz ?_2039
    cmp ebx, ecx
    jnc ?_2040
?_2037: cmp dword [ebx], -1
    jnz ?_2038
    add ebx, 68
    cmp ebx, ecx
    jnc ?_2040
    jmp ?_2037
?_2038: mov ecx, 17
    mov esi, ebx
    mov edi, edx
    xor eax, eax
    rep movsd
    mov esi, dword [esp+1CH]
    mov ecx, 17
    mov edi, ebx
    rep stosd
    mov eax, dword [esp+14H]
    mov dword [ebx], -1
    cmp ebx, eax
    mov eax, dword [esp+20H]
    jnc ?_2040
    mov ecx, dword [esp+14H]
?_2039: mov edi, dword [esp+18H]
    add edx, 68
    cmp edx, edi
    jc ?_2036
?_2040: mov edx, dword [esi+4H]
    pop edi
    mov dword [eax+4H], edx
    mov cx, word [esi+8H]
    mov dword [esi+4H], -1
    mov word [eax+8H], cx
    mov word [esi+8H], -1
    mov edx, dword [?_5628]
    add edx, 10
    mov ecx, 255
    mov word [eax+0AH], dx
    mov byte [eax+0CH], cl
    mov word [esi+0AH], cx
    mov eax, dword [?_5380]
    mov dword [ebp+15H], eax
    mov eax, dword [ebp+11H]
    test eax, eax
    jle ?_2041
    xor ecx, ecx
    push eax
    mov cl, byte [?_5532]
    xor edx, edx
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    lea ecx, [eax+eax*2]
    mov eax, dword [esp+28H]
    mov dx, word [?_5672+ecx*4]
    mov ecx, dword [eax+4H]
    push edx
    push ecx
    call ?_2579
    fild dword [ebp+11H]
    mov edx, dword [ebp+0DH]
    fmul dword [?_4925+edx*4]
    call ?_3298
    xor ecx, ecx
    push eax
    mov cl, byte [?_5532]
    mov edx, dword [esp+1CH]
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    xor ecx, ecx
    lea eax, [eax+eax*2]
    mov cx, word [?_5672+eax*4]
    xor eax, eax
    mov ax, word [edx+27H]
    push ecx
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5634+eax*4]
    push ecx
    call ?_2564
    add esp, 24
?_2041: pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 20
    ret
