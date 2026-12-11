; ---- 1001855B ----
?_2825:
    xor edi, edi
    mov ebx, 256
?_2826: mov ecx, dword [?_5690]
    mov al, byte [edi+ecx]
    lea esi, [edi+ecx]
    test al, al
    jz ?_2827
    and eax, 0FFH
    push eax
    call ?_2693
    add esp, 4
    cmp eax, 2
    jnz ?_2827
    mov dx, word [esi+27H]
    cmp dx, word [ebp]
    jnz ?_2827
    mov ecx, dword [?_5547]
    xor eax, eax
    mov ax, word [ecx]
    push eax
    push eax
    push esi
    call ?_2713
    add esp, 12
?_2827: add edi, 169
    dec ebx
    jnz ?_2826
    mov ax, word [ebp]
    push eax
    mov dword [esp+20H], eax
    call ?_2968
    mov edx, dword [esp+468H]
    mov dword [esp+1CH], eax
    push edx
    call ?_2817
    mov ebx, eax
    add esp, 8
    test ebx, ebx
    jnz ?_2828
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    add esp, 1100
    ret
