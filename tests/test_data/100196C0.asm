; ---- 100196C0 ----
?_2929:
    mov eax, dword [esp+4H]
    push esi
    push 9
    push 4
    push 1
    push eax
    xor esi, esi
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2932
    mov edx, dword [esp+0CH]
    push edi
    and edx, 0FFH
    mov ecx, edx
    shl ecx, 6
    sub ecx, edx
    lea edi, [ecx+ecx*2]
?_2930: mov cx, word [?_5672+edi*4]
    cmp cx, word [eax]
    jnz ?_2931
    add esi, dword [eax+0EH]
?_2931: call ?_2461
    test eax, eax
    jnz ?_2930
    mov eax, esi
    pop edi
    pop esi
    ret
