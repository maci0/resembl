; ---- 10010850 ----
?_1931:
    mov eax, dword [esp+4H]
    xor ecx, ecx
    push ebx
    push ebp
    mov cl, byte [eax]
    push esi
    push edi
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    mov eax, dword [?_5668]
    add eax, ecx
    mov cl, byte [eax+edx*4]
    lea eax, [eax+edx*4]
    cmp cl, 29
    jne ?_1935
    mov al, byte [eax+247H]
    cmp al, 1
    jc ?_1935
    cmp al, 3
    ja ?_1935
    mov ebx, dword [esp+18H]
    xor ebp, ebp
    test ebx, ebx
    jle ?_1934
?_1932: mov ecx, dword [esp+14H]
    push 0
    push ?_1914
    push 0
    push ecx
    push 0
    call ?_1915
    mov esi, eax
    add esp, 20
    test esi, esi
    je ?_1934
    mov edx, dword [esi+10H]
    mov eax, dword [?_5380]
    mov dword [edx], eax
    mov eax, dword [?_5380]
    inc eax
    mov dword [?_5380], eax
    mov ecx, dword [esi+10H]
    mov edx, dword [ecx]
    mov word [esi+8H], 32767
    mov dword [esi+4H], edx
    mov eax, dword [?_5628]
    add eax, 5
    mov byte [esi+0CH], -1
    mov word [esi+0AH], ax
    xor edi, edi
?_1933: push 8
    call ?_3022
    and eax, 0FFFFH
    add esp, 4
    mov dword [esp+18H], eax
    fild dword [esp+18H]
    fmul dword [?_4934]
    fadd dword [?_4933]
    call ?_3298
    mov ecx, dword [esi+10H]
    inc edi
    cmp edi, 5
    mov byte [ecx+edi+23H], al
    jl ?_1933
    push 9
    call ?_3022
    mov edx, dword [esi+10H]
    and eax, 0FFFFH
    inc eax
    push 2
    mov dword [edx+2CH], eax
    call ?_3022
    mov ecx, dword [esi+10H]
    and eax, 0FFFFH
    inc eax
    push 94
    mov dword [ecx+30H], eax
    call ?_3022
    mov edx, dword [esi+10H]
    and eax, 0FFFFH
    inc eax
    push 4
    mov dword [edx+34H], eax
    call ?_3022
    mov ecx, dword [?_5628]
    mov edx, dword [esi+10H]
    and eax, 0FFFFH
    push 2
    sub ecx, eax
    dec ecx
    mov dword [edx+40H], ecx
    call ?_3022
    mov ecx, dword [esi+10H]
    and eax, 0FFFFH
    push 16
    mov dword [ecx+38H], eax
    call ?_3022
    push 16
    call ?_3022
    push 16
    call ?_3022
    add esp, 32
    inc ebp
    cmp ebp, ebx
    jl ?_1932
?_1934: pop edi
    mov eax, ebp
    pop esi
    pop ebp
    pop ebx
    ret
