; ---- 10006440 ----
?_0630:
    push ecx
    push ebx
    mov ebx, dword [esp+0CH]
    push ebp
    push esi
    mov esi, dword [esp+18H]
    mov ebp, dword [ebx+34H]
    push edi
    mov edi, dword [ebx+30H]
    mov eax, dword [esi+0CH]
    cmp edi, ebp
    mov dword [esp+10H], eax
    mov dword [esp+18H], edi
    jbe ?_0631
    mov ebp, dword [ebx+2CH]
?_0631: mov eax, dword [esi+10H]
    sub ebp, edi
    cmp ebp, eax
    jbe ?_0632
    mov ebp, eax
?_0632: test ebp, ebp
    jz ?_0633
    cmp dword [esp+20H], -5
    jnz ?_0633
    mov dword [esp+20H], 0
?_0633: mov edx, dword [esi+14H]
    sub eax, ebp
    add edx, ebp
    mov dword [esi+10H], eax
    mov dword [esi+14H], edx
    mov eax, dword [ebx+38H]
    test eax, eax
    jz ?_0634
    mov ecx, dword [ebx+3CH]
    push ebp
    push edi
    push ecx
    call eax
    mov dword [ebx+3CH], eax
    add esp, 12
    mov dword [esi+30H], eax
?_0634: mov ecx, ebp
    mov esi, edi
    mov edi, dword [esp+10H]
    mov edx, ecx
    shr ecx, 2
    rep movsd
    mov eax, dword [esp+18H]
    mov ecx, edx
    and ecx, 03H
    add eax, ebp
    rep movsb
    mov edi, dword [esp+10H]
    mov ecx, dword [ebx+2CH]
    add edi, ebp
    cmp eax, ecx
    mov dword [esp+10H], edi
    jne ?_0639
    mov eax, dword [ebx+34H]
    mov esi, dword [ebx+28H]
    cmp eax, ecx
    mov dword [esp+18H], esi
    jnz ?_0635
    mov dword [ebx+34H], esi
?_0635: mov edi, dword [esp+1CH]
    mov ebp, dword [ebx+34H]
    sub ebp, esi
    mov eax, dword [edi+10H]
    cmp ebp, eax
    jbe ?_0636
    mov ebp, eax
?_0636: test ebp, ebp
    jz ?_0637
    cmp dword [esp+20H], -5
    jnz ?_0637
    mov dword [esp+20H], 0
?_0637: mov edx, dword [edi+14H]
    sub eax, ebp
    add edx, ebp
    mov dword [edi+10H], eax
    mov dword [edi+14H], edx
    mov eax, dword [ebx+38H]
    test eax, eax
    jz ?_0638
    mov ecx, dword [ebx+3CH]
    push ebp
    push esi
    push ecx
    call eax
    mov dword [ebx+3CH], eax
    add esp, 12
    mov dword [edi+30H], eax
?_0638: mov eax, dword [esp+10H]
    mov ecx, ebp
    mov edx, ecx
    mov edi, eax
    shr ecx, 2
    rep movsd
    add eax, ebp
    mov ecx, edx
    mov dword [esp+10H], eax
    mov eax, dword [esp+18H]
    and ecx, 03H
    add eax, ebp
    rep movsb
    mov dword [esp+18H], eax
?_0639: mov ecx, dword [esp+1CH]
    mov edx, dword [esp+10H]
    pop edi
    pop esi
    mov dword [ecx+0CH], edx
    mov dword [ebx+30H], eax
    mov eax, dword [esp+18H]
    pop ebp
    pop ebx
    pop ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_0640: push ebp
    mov ebp, esp
    sub esp, 280
    mov eax, dword [?_5522]
    push ebx
    xor ebx, ebx
    push esi
    cmp eax, ebx
    push edi
    jnz ?_0641
    push ?_5142
    push 147
    push ?_5141
    call ?_0258
    add esp, 12
    xor eax, eax
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
